"""Root ADK agent hierarchy and App definition (discovered by `adk web` / `adk run`)."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps.app import App, EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models.base_llm import BaseLlm
from google.adk.models.google_llm import Gemini
from google.adk.tools import load_artifacts, load_memory
from google.genai import types

from trailcraft.config import Settings, get_settings
from trailcraft.observability.metrics import MetricsRegistry
from trailcraft.plugins.lifecycle_plugin import ObservabilityAndGuardrailPlugin
from trailcraft.prompts import root_orchestrator_instruction
from trailcraft.sub_agents.planning_loop import build_refinement_loop_agent
from trailcraft.sub_agents.preference_agent import build_preference_agent
from trailcraft.sub_agents.publisher_agent import build_publisher_agent
from trailcraft.sub_agents.research_agents import (
    build_intake_validator_agent,
    build_parallel_research_agent,
)
from trailcraft.sub_agents.saved_trips_agent import build_saved_trips_agent
from trailcraft.tools.mcp_toolset import build_eco_standards_mcp_toolset

_TRANSIENT_PIPELINE_KEYS = (
    "review_iteration",
    "plan_approved",
    "critic_feedback",
    "critic_verdict",
    "last_budget_check",
)


def _reset_planning_cycle_state(callback_context: CallbackContext) -> types.Content | None:
    """Clear per-plan workflow keys before a new multi-stage trip planning run begins."""
    for key in _TRANSIENT_PIPELINE_KEYS:
        if key == "review_iteration":
            callback_context.state[key] = 0
        elif key == "plan_approved":
            callback_context.state[key] = False
        else:
            callback_context.state[key] = None
    return None


def build_retry_gemini(model_name: str, settings: Settings) -> Gemini:
    """Construct a Gemini ADK model configured with exponential backoff on transient failures."""
    return Gemini(
        model=model_name,
        retry_options=types.HttpRetryOptions(
            attempts=settings.http_retry_attempts,
            initial_delay=settings.http_retry_initial_delay,
            exp_base=settings.http_retry_exp_base,
            http_status_codes=[429, 500, 503, 504],
        ),
    )


def build_root_agent(
    settings: Settings | None = None,
    *,
    model_override: str | BaseLlm | None = None,
) -> LlmAgent:
    """Assemble the complete TrailCraft multi-agent hierarchy.

    Topology:
        trailcraft_concierge (LlmAgent router)
        ├── preference_agent (LlmAgent -> user:* scoped defaults)
        ├── trip_planning_pipeline (SequentialAgent)
        │   ├── intake_validator_agent (LlmAgent, output_schema=TripBrief)
        │   ├── parallel_research_agent (ParallelAgent)
        │   │   ├── transit_carbon_agent
        │   │   ├── lodging_activity_agent
        │   │   └── weather_advisory_agent
        │   ├── refinement_loop_agent (LoopAgent, max_iterations=N)
        │   │   ├── itinerary_planner_agent
        │   │   └── plan_critic_agent (escalates via submit_review_decision)
        │   └── booking_brief_publisher_agent (saves versioned ADK artifact)
        └── saved_trips_agent (LlmAgent -> SQLite CRUD + load_artifacts + load_memory)
    """
    cfg = settings or get_settings()
    model: str | BaseLlm = model_override or build_retry_gemini(cfg.primary_model, cfg)
    gen_config = types.GenerateContentConfig(temperature=cfg.temperature)
    mcp_toolset: Any | None = build_eco_standards_mcp_toolset(cfg)

    intake_agent = build_intake_validator_agent(model, gen_config)
    parallel_research = build_parallel_research_agent(model, gen_config, mcp_toolset=mcp_toolset)
    refinement_loop = build_refinement_loop_agent(
        model, gen_config, max_iterations=cfg.max_critic_iterations
    )
    publisher_agent = build_publisher_agent(model, gen_config)

    trip_planning_pipeline = SequentialAgent(
        name="trip_planning_pipeline",
        description=(
            "End-to-end sustainable weekend trip planner: validates constraints into a TripBrief, "
            "researches transit/carbon, eco-lodging/activities, and weather concurrently, refines "
            "the itinerary through a strict budget/eco critic loop, and saves a Markdown artifact."
        ),
        before_agent_callback=_reset_planning_cycle_state,
        sub_agents=[intake_agent, parallel_research, refinement_loop, publisher_agent],
    )

    return LlmAgent(
        name="trailcraft_concierge",
        model=model,
        description="Sustainable Weekend Trip Concierge orchestrating preferences, planning, and saved trips.",
        instruction=root_orchestrator_instruction,
        tools=[load_memory, load_artifacts],
        sub_agents=[
            build_preference_agent(model, gen_config),
            trip_planning_pipeline,
            build_saved_trips_agent(model, gen_config),
        ],
        generate_content_config=gen_config,
    )


def build_adk_app(
    settings: Settings | None = None,
    *,
    model_override: BaseLlm | None = None,
    summary_model_override: BaseLlm | None = None,
    metrics: MetricsRegistry | None = None,
    enable_compaction: bool | None = None,
) -> App:
    """Wrap the root agent in an ADK `App` with lifecycle plugins and context compaction."""
    cfg = settings or get_settings()
    agent = build_root_agent(cfg, model_override=model_override)
    use_compaction = cfg.enable_compaction if enable_compaction is None else enable_compaction

    compaction_config: EventsCompactionConfig | None = None
    if use_compaction:
        summary_llm: BaseLlm = summary_model_override or build_retry_gemini(cfg.summary_model, cfg)
        compaction_config = EventsCompactionConfig(
            summarizer=LlmEventSummarizer(llm=summary_llm),
            compaction_interval=cfg.compaction_interval,
            overlap_size=cfg.compaction_overlap,
            token_threshold=cfg.compaction_token_threshold,
            event_retention_size=cfg.compaction_retention_events,
        )

    plugin = ObservabilityAndGuardrailPlugin(cfg, metrics=metrics)
    return App(
        name=cfg.app_name,
        root_agent=agent,
        plugins=[plugin],
        events_compaction_config=compaction_config,
    )


# Standard module-level symbols expected by `adk web` and `adk run`.
app = build_adk_app()
root_agent = app.root_agent
