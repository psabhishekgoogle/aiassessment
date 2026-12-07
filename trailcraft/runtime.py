"""Runtime facade wrapping ADK Runner, persistence setup, streaming, and offline demo execution."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

from google.adk.apps.app import App
from google.adk.models.base_llm import BaseLlm
from google.adk.runners import Runner
from google.genai import types

from trailcraft.agent import build_adk_app
from trailcraft.config import Settings, get_settings
from trailcraft.observability.logging import (
    bind_log_context,
    configure_logging,
    get_logger,
    reset_log_context,
)
from trailcraft.observability.metrics import MetricsRegistry, get_metrics_registry
from trailcraft.observability.telemetry import configure_telemetry, get_tracer
from trailcraft.schemas import ChatResponse, DemoPlanResponse, ReviewVerdict, TripBrief
from trailcraft.storage.factories import StorageBundle, build_storage_bundle
from trailcraft.tools.catalog_tools import (
    compare_transit_options,
    get_weather_advisory,
    search_destinations,
    search_lodging_and_activities,
)
from trailcraft.tools.common import normalize_tags, slugify
from trailcraft.tools.planning_tools import calculate_trip_budget_and_carbon, generate_packing_list
from trailcraft.tools.trip_tools import set_trip_store

logger = get_logger(__name__)


def _event_text(event: Any) -> str:
    content = getattr(event, "content", None)
    if not content or not getattr(content, "parts", None):
        return ""
    return "".join(str(p.text) for p in content.parts if getattr(p, "text", None)).strip()


class TrailCraftRuntime:
    """High-level async wrapper orchestrating ADK sessions, streaming events, and observability."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model_override: BaseLlm | None = None,
        summary_model_override: BaseLlm | None = None,
        metrics: MetricsRegistry | None = None,
        enable_compaction: bool | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        configure_logging(level=self.settings.log_level, log_format=self.settings.log_format)
        configure_telemetry(self.settings)
        self.metrics = metrics or get_metrics_registry()
        self.storage: StorageBundle = build_storage_bundle(self.settings)
        set_trip_store(self.storage.trip_store)
        self.adk_app: App = build_adk_app(
            self.settings,
            model_override=model_override,
            summary_model_override=summary_model_override,
            metrics=self.metrics,
            enable_compaction=enable_compaction,
        )
        self.runner = Runner(
            app=self.adk_app,
            session_service=self.storage.session_service,
            memory_service=self.storage.memory_service,
            artifact_service=self.storage.artifact_service,
        )

    async def ensure_session(self, *, user_id: str, session_id: str | None = None) -> str:
        """Fetch an existing session or create a new one under `(app_name, user_id)`."""
        sid = session_id or f"sess-{uuid.uuid4().hex[:12]}"
        existing = await self.storage.session_service.get_session(
            app_name=self.settings.app_name,
            user_id=user_id,
            session_id=sid,
        )
        if existing is None:
            await self.storage.session_service.create_session(
                app_name=self.settings.app_name,
                user_id=user_id,
                session_id=sid,
            )
        return sid

    async def chat(
        self,
        *,
        user_id: str,
        message: str,
        session_id: str | None = None,
    ) -> ChatResponse:
        """Execute one user turn against the ADK Runner and return reply + trace metadata."""
        sid = await self.ensure_session(user_id=user_id, session_id=session_id)
        trace_id = uuid.uuid4().hex
        token = bind_log_context(trace_id=trace_id, session_id=sid, user_id=user_id)
        agents_invoked: list[str] = []
        reply_chunks: list[str] = []
        events_count = 0

        try:
            content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
            async for event in self.runner.run_async(
                user_id=user_id,
                session_id=sid,
                new_message=content,
            ):
                events_count += 1
                author = getattr(event, "author", None)
                if author and author != "user" and author not in agents_invoked:
                    agents_invoked.append(author)
                text = _event_text(event)
                if text and event.is_final_response():
                    reply_chunks.append(text)

            artifacts = await self.storage.artifact_service.list_artifact_keys(
                app_name=self.settings.app_name,
                user_id=user_id,
                session_id=sid,
            )
            reply = "\n\n".join(reply_chunks).strip() or "No response generated for this turn."
            return ChatResponse(
                session_id=sid,
                user_id=user_id,
                trace_id=trace_id,
                reply=reply,
                events_count=events_count,
                agents_invoked=agents_invoked,
                artifacts=sorted(artifacts),
                metrics_snapshot=self.metrics.snapshot(),
            )
        finally:
            reset_log_context(token)

    async def stream_chat(
        self,
        *,
        user_id: str,
        message: str,
        session_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield structured incremental events suitable for Server-Sent Events (SSE)."""
        sid = await self.ensure_session(user_id=user_id, session_id=session_id)
        trace_id = uuid.uuid4().hex
        token = bind_log_context(trace_id=trace_id, session_id=sid, user_id=user_id)
        yield {"type": "start", "session_id": sid, "trace_id": trace_id}
        try:
            content = types.Content(role="user", parts=[types.Part.from_text(text=message)])
            async for event in self.runner.run_async(
                user_id=user_id,
                session_id=sid,
                new_message=content,
            ):
                text = _event_text(event)
                yield {
                    "type": "final" if event.is_final_response() else "step",
                    "author": getattr(event, "author", "unknown"),
                    "text": text,
                }
            yield {"type": "done", "session_id": sid, "trace_id": trace_id}
        finally:
            reset_log_context(token)

    async def get_session_summary(self, *, user_id: str, session_id: str) -> dict[str, Any] | None:
        """Return safe session metadata, state keys, event count, and saved artifact keys."""
        session = await self.storage.session_service.get_session(
            app_name=self.settings.app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            return None
        artifacts = await self.storage.artifact_service.list_artifact_keys(
            app_name=self.settings.app_name,
            user_id=user_id,
            session_id=session_id,
        )
        public_state = {k: v for k, v in session.state.items() if not k.startswith("temp:")}
        return {
            "session_id": session.id,
            "user_id": session.user_id,
            "app_name": session.app_name,
            "events_count": len(session.events),
            "state": public_state,
            "artifacts": sorted(artifacts),
        }

    async def close(self) -> None:
        """Close underlying runner resources cleanly."""
        await self.runner.close()


async def run_offline_demo(
    brief: TripBrief,
    *,
    settings: Settings | None = None,
) -> DemoPlanResponse:
    """Execute the deterministic 4-stage synthetic workflow locally without an API key.

    Exercises the exact same catalog tools, concurrent fan-out (`asyncio.gather`),
    iterative planner-critic budget self-correction, OpenTelemetry spans, metrics, and
    Markdown artifact output used by the live Gemini-powered ADK pipeline.
    """
    cfg = settings or get_settings()
    configure_logging(level=cfg.log_level, log_format=cfg.log_format)
    configure_telemetry(cfg)
    cfg.ensure_data_dir()
    tracer = get_tracer()
    metrics = get_metrics_registry()
    trace_id = uuid.uuid4().hex
    step_free = any(
        tok in " ".join(brief.accessibility_needs).lower()
        for tok in ("step_free", "step-free", "wheelchair", "mobility")
    )

    with tracer.start_as_current_span(
        "trailcraft.offline_demo",
        attributes={"app.origin": brief.origin_city, "app.budget_usd": brief.max_budget_usd},
    ):
        dest_res = search_destinations(
            origin_city=brief.origin_city,
            query=brief.destination_query,
            interests=brief.interests,
            max_transit_hours=brief.max_transit_hours,
            step_free_only=step_free,
            limit=3,
        )
        if dest_res["status"] != "success":
            raise ValueError(dest_res["message"])
        destination = dest_res["data"]["destinations"][0]
        dest_id = destination["id"]

        # Stage 2: concurrent research mirrors ParallelAgent fan-out
        with tracer.start_as_current_span("trailcraft.offline_demo.parallel_research"):
            transit_res, local_res, weather_res = await asyncio.gather(
                asyncio.to_thread(
                    compare_transit_options,
                    brief.origin_city,
                    dest_id,
                    brief.travelers,
                    brief.prefer_low_carbon,
                    step_free,
                ),
                asyncio.to_thread(
                    search_lodging_and_activities,
                    dest_id,
                    500.0,
                    brief.interests,
                    step_free,
                    False,
                ),
                asyncio.to_thread(get_weather_advisory, dest_id, brief.season),
            )

        routes = transit_res["data"]["routes"]
        lodgings = local_res["data"]["lodgings"]
        activities = local_res["data"]["activities"]
        weather = weather_res["data"]
        needs_indoor = bool(weather["indoor_backup_recommended"])

        # Candidate combinations ordered from richer comfort option down to thriftier eco option
        # so the critic loop genuinely demonstrates self-correction when the first draft is over budget.
        candidate_combos: list[
            tuple[dict[str, Any], dict[str, Any], str, list[dict[str, Any]]]
        ] = []
        ordered_stays = list(reversed(lodgings))
        for stay in ordered_stays:
            for tier in ("moderate", "shoestring"):
                for route in routes:
                    chosen_acts = activities[:3]
                    if needs_indoor and not any(a["indoor"] for a in chosen_acts):
                        indoor = next((a for a in activities if a["indoor"]), None)
                        if indoor:
                            chosen_acts = [*chosen_acts[:2], indoor]
                    candidate_combos.append((route, stay, tier, chosen_acts))
                # Also consider a 2-activity variant for tight budgets
                chosen_short = activities[:2]
                if needs_indoor and not any(a["indoor"] for a in chosen_short):
                    indoor = next((a for a in activities if a["indoor"]), None)
                    if indoor:
                        chosen_short = [chosen_short[0], indoor]
                candidate_combos.append((routes[0], stay, "shoestring", chosen_short))

        review_history: list[ReviewVerdict] = []
        chosen_route, chosen_stay, _chosen_tier, chosen_acts = candidate_combos[0]
        budget_data: dict[str, Any] = {}

        # Stage 3: iterative critic self-correction bounded by cfg.max_critic_iterations
        with tracer.start_as_current_span("trailcraft.offline_demo.refinement_loop"):
            for iteration in range(1, cfg.max_critic_iterations + 1):
                combo_idx = (
                    0
                    if iteration == 1
                    else min(
                        len(candidate_combos) - 1,
                        iteration * max(1, len(candidate_combos) // cfg.max_critic_iterations),
                    )
                )
                if iteration == cfg.max_critic_iterations:
                    # On the final pass, choose the highest-eco compliant option if one exists
                    for cand in reversed(candidate_combos):
                        probe = calculate_trip_budget_and_carbon(
                            origin_city=brief.origin_city,
                            destination_id=dest_id,
                            transit_mode=cand[0]["mode"],
                            lodging_id=cand[1]["id"],
                            activity_ids=[a["id"] for a in cand[3]],
                            nights=brief.nights,
                            travelers=brief.travelers,
                            meal_tier=cand[2],
                            max_budget_usd=brief.max_budget_usd,
                            max_co2_kg_per_traveler=brief.max_co2_kg_per_traveler,
                        )["data"]
                        if probe["within_budget"] and probe["within_carbon_target"]:
                            chosen_route, chosen_stay, _chosen_tier, chosen_acts = cand
                            break
                    else:
                        chosen_route, chosen_stay, _chosen_tier, chosen_acts = candidate_combos[-1]
                else:
                    chosen_route, chosen_stay, _chosen_tier, chosen_acts = candidate_combos[
                        combo_idx
                    ]

                calc = calculate_trip_budget_and_carbon(
                    origin_city=brief.origin_city,
                    destination_id=dest_id,
                    transit_mode=chosen_route["mode"],
                    lodging_id=chosen_stay["id"],
                    activity_ids=[a["id"] for a in chosen_acts],
                    nights=brief.nights,
                    travelers=brief.travelers,
                    meal_tier=_chosen_tier,
                    max_budget_usd=brief.max_budget_usd,
                    max_co2_kg_per_traveler=brief.max_co2_kg_per_traveler,
                )
                budget_data = calc["data"]

                blocking: list[str] = []
                suggestions: list[str] = []
                if not budget_data["within_budget"]:
                    over = abs(budget_data["budget_headroom_usd"])
                    blocking.append(f"Total cost exceeds budget by ${over:.2f}.")
                    suggestions.append(
                        "Switch to a lower-rate certified inn, electric bus, or shoestring meal tier."
                    )
                if brief.prefer_low_carbon and not budget_data["within_carbon_target"]:
                    blocking.append("Per-traveler CO2e exceeds target ceiling.")
                    suggestions.append("Choose rail or electric_bus to lower transport emissions.")
                weather_ok = (not needs_indoor) or bool(budget_data["has_indoor_activity"])
                if not weather_ok:
                    blocking.append("High seasonal rain chance without an indoor backup activity.")
                access_ok = (not step_free) or bool(budget_data["all_step_free"])
                if not access_ok:
                    blocking.append("Selected combination contains non-step-free segments.")
                transit_ok = float(chosen_route["one_way_hours"]) <= brief.max_transit_hours

                verdict = ReviewVerdict(
                    approved=len(blocking) == 0,
                    iteration=iteration,
                    within_budget=bool(budget_data["within_budget"]),
                    within_carbon_target=bool(budget_data["within_carbon_target"]),
                    within_transit_limit=transit_ok,
                    accessibility_checked=access_ok,
                    weather_adapted=weather_ok,
                    score=int(budget_data["eco_score"])
                    if not blocking
                    else max(40, int(budget_data["eco_score"]) - 25),
                    blocking_issues=blocking,
                    suggestions=suggestions,
                )
                review_history.append(verdict)
                metrics.inc(
                    "critic.review.decisions", labels={"approved": str(verdict.approved).lower()}
                )
                if verdict.approved:
                    break

        tags = normalize_tags([tag for act in chosen_acts for tag in act["tags"]])
        packing = generate_packing_list(
            season=brief.season,
            rain_chance_pct=int(weather["rain_chance_pct"]),
            activity_tags=tags,
            prefer_low_waste=True,
        )["data"]["items"]

        items_md = "\n".join(
            f"- **{act['name']}** (`{act['id']}`): {act['duration_hours']}h, "
            f"${act['cost_per_person_usd']:.0f}/person ({'Indoor' if act['indoor'] else 'Outdoor'})"
            for act in chosen_acts
        )
        costs = budget_data["itemized_cost_usd"]
        carbon = budget_data["carbon_kg_co2e"]
        summary_md = (
            f"# {destination['name']} — {brief.nights}-Night Sustainable Weekend Brief\n\n"
            "> *Synthetic Demo Output — generated offline from TrailCraft's fictional sample catalog.*\n\n"
            f"- **Route:** {brief.origin_city} -> {destination['name']} via {chosen_route['label']} "
            f"(`{chosen_route['id']}`, {chosen_route['one_way_hours']}h one-way)\n"
            f"- **Stay:** {chosen_stay['name']} (`{chosen_stay['id']}`, {chosen_stay['certification']})\n"
            f"- **Weather ({brief.season}):** {weather['condition']}, "
            f"{weather['temp_c_range'][0]}-{weather['temp_c_range'][1]} C, {weather['rain_chance_pct']}% rain chance\n"
            f"- **Total Cost:** ${costs['total']:.2f} / ${brief.max_budget_usd:.2f} "
            f"(transit ${costs['transit']:.2f}, lodging ${costs['lodging']:.2f}, "
            f"meals ${costs['meals']:.2f}, activities ${costs['activities']:.2f})\n"
            f"- **Carbon Footprint:** {carbon['total_per_traveler']} kg CO2e/traveler "
            f"({carbon['total_group']} kg group total)\n"
            f"- **Eco-Score:** {budget_data['eco_score']}/100 | "
            f"**Critic Iterations:** {len(review_history)} (Approved: {review_history[-1].approved})\n\n"
            f"## Planned Activities\n{items_md}\n\n"
            "## Packing Checklist\n" + "\n".join(f"- {item}" for item in packing) + "\n"
        )

        artifact_dir = cfg.artifacts_dir
        artifact_dir.mkdir(parents=True, exist_ok=True)
        artifact_file = artifact_dir / f"demo-itinerary-{slugify(dest_id)}.md"
        artifact_file.write_text(summary_md, encoding="utf-8")

        return DemoPlanResponse(
            trace_id=trace_id,
            trip_brief=brief,
            selected_destination=destination,
            selected_transit=chosen_route,
            selected_lodging=chosen_stay,
            selected_activities=chosen_acts,
            weather_advisory=weather,
            budget_and_carbon=budget_data,
            review_history=review_history,
            packing_list=packing,
            artifact_path=str(artifact_file),
            summary_markdown=summary_md,
        )
