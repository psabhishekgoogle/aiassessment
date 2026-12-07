"""Deterministic budget/carbon verification, LoopAgent critic exit tool, and packing generator."""

from __future__ import annotations

import math
from typing import Any

from google.adk.tools.tool_context import ToolContext

from trailcraft.data.catalog import (
    ACTIVITIES,
    DESTINATIONS,
    ECO_CERTIFICATIONS,
    LODGINGS,
    build_transit_routes,
)
from trailcraft.observability.metrics import get_metrics_registry
from trailcraft.schemas import ReviewVerdict
from trailcraft.tools.common import err, normalize_tags, ok

_LODGING_BY_ID = {stay["id"]: stay for stay in LODGINGS}
_ACTIVITY_BY_ID = {act["id"]: act for act in ACTIVITIES}
_VALID_TIERS = ("shoestring", "moderate", "comfort")


def calculate_trip_budget_and_carbon(
    origin_city: str,
    destination_id: str,
    transit_mode: str,
    lodging_id: str,
    activity_ids: list[str],
    nights: int = 2,
    travelers: int = 2,
    meal_tier: str = "moderate",
    max_budget_usd: float = 650.0,
    max_co2_kg_per_traveler: float = 60.0,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Deterministically calculate itemized trip cost, CO2e footprint, and sustainability score.

    Stores the latest verified calculation in session state key `last_budget_check` so the
    downstream quality critic audits exact arithmetic instead of LLM mental math.

    Args:
        origin_city: Departure city.
        destination_id: Synthetic destination slug (e.g., "cedar-bay").
        transit_mode: Route mode ("rail", "electric_bus", "ferry_rail", "ev_carshare", "regional_flight").
        lodging_id: Synthetic eco-lodging identifier (e.g., "stay-cb-01").
        activity_ids: List of activity identifiers located at `destination_id`.
        nights: Overnight stays (1 to 7).
        travelers: Traveler count (1 to 8).
        meal_tier: Daily dining estimate tier ("shoestring", "moderate", or "comfort").
        max_budget_usd: Hard total group budget ceiling in USD.
        max_co2_kg_per_traveler: Round-trip carbon ceiling per traveler in kg CO2e.
        tool_context: Optional ADK tool context for saving `last_budget_check`.

    Returns:
        Structured envelope with full itemized breakdown, budget headroom, carbon totals,
        flight baseline savings, eco_score (0-100), and `has_indoor_activity` / `all_step_free` flags.
    """
    dest_key = destination_id.strip().lower()
    if dest_key not in DESTINATIONS:
        return err(
            error_code="UNKNOWN_DESTINATION",
            message=f"Unknown destination_id '{destination_id}'.",
            data={"available_destination_ids": sorted(DESTINATIONS.keys())},
        )
    if not 1 <= nights <= 7:
        return err(error_code="INVALID_NIGHTS", message="nights must be between 1 and 7.")
    if not 1 <= travelers <= 8:
        return err(error_code="INVALID_TRAVELERS", message="travelers must be between 1 and 8.")
    tier = meal_tier.strip().lower()
    if tier not in _VALID_TIERS:
        return err(
            error_code="INVALID_MEAL_TIER", message=f"meal_tier must be one of {_VALID_TIERS}."
        )
    if max_budget_usd <= 0:
        return err(error_code="INVALID_BUDGET", message="max_budget_usd must be positive.")

    routes = build_transit_routes(origin_city, dest_key)
    mode_key = transit_mode.strip().lower()
    route = next((r for r in routes if r["mode"] == mode_key), None)
    if route is None:
        return err(
            error_code="UNAVAILABLE_TRANSIT_MODE",
            message=f"Transit mode '{transit_mode}' is unavailable for {origin_city} -> {dest_key}.",
            data={"available_modes": [r["mode"] for r in routes]},
        )

    stay = _LODGING_BY_ID.get(lodging_id.strip())
    if stay is None or stay["destination_id"] != dest_key:
        valid_stays = [s["id"] for s in LODGINGS if s["destination_id"] == dest_key]
        return err(
            error_code="INVALID_LODGING",
            message=f"lodging_id '{lodging_id}' does not belong to '{dest_key}'.",
            data={"available_lodging_ids": valid_stays},
        )

    unique_act_ids = list(dict.fromkeys(aid.strip() for aid in activity_ids if aid.strip()))
    selected_activities: list[dict[str, Any]] = []
    invalid_ids: list[str] = []
    for aid in unique_act_ids:
        act = _ACTIVITY_BY_ID.get(aid)
        if act is None or act["destination_id"] != dest_key:
            invalid_ids.append(aid)
        else:
            selected_activities.append(act)
    if invalid_ids:
        valid_acts = [a["id"] for a in ACTIVITIES if a["destination_id"] == dest_key]
        return err(
            error_code="INVALID_ACTIVITIES",
            message=f"Activity ID(s) {invalid_ids} do not exist for '{dest_key}'.",
            data={"available_activity_ids": valid_acts},
        )

    dest = DESTINATIONS[dest_key]
    rooms_needed = math.ceil(travelers / int(stay["max_guests_per_room"]))
    days = nights + 1

    transit_cost = round(route["round_trip_fare_per_traveler_usd"] * travelers, 2)
    lodging_cost = round(stay["nightly_rate_usd"] * nights * rooms_needed, 2)
    meals_cost = round(dest["meal_cost_per_day_usd"][tier] * days * travelers, 2)
    activities_cost = round(
        sum(a["cost_per_person_usd"] for a in selected_activities) * travelers, 2
    )
    total_cost = round(transit_cost + lodging_cost + meals_cost + activities_cost, 2)
    headroom = round(max_budget_usd - total_cost, 2)

    transit_co2_pp = float(route["round_trip_co2_kg_per_traveler"])
    lodging_co2_pp = round(nights * (3.2 if stay["certification"] == "GREEN-LEAF-GOLD" else 4.8), 1)
    activities_co2_pp = round(sum(float(a["co2_kg_per_person"]) for a in selected_activities), 1)
    total_co2_pp = round(transit_co2_pp + lodging_co2_pp + activities_co2_pp, 1)
    total_co2_group = round(total_co2_pp * travelers, 1)

    cert_bonus = int(ECO_CERTIFICATIONS.get(stay["certification"], {}).get("score_bonus", 0))
    mode_adjustment = {
        "electric_bus": 8,
        "rail": 7,
        "ferry_rail": 5,
        "ev_carshare": 1,
        "regional_flight": -30,
    }.get(mode_key, 0)
    eco_score = max(0, min(100, round(dest["base_eco_score"] * 0.8 + cert_bonus + mode_adjustment)))

    payload: dict[str, Any] = {
        "origin_city": origin_city.strip(),
        "destination_id": dest_key,
        "destination_name": dest["name"],
        "transit_mode": mode_key,
        "one_way_hours": route["one_way_hours"],
        "lodging_id": stay["id"],
        "lodging_name": stay["name"],
        "rooms_needed": rooms_needed,
        "activity_ids": [a["id"] for a in selected_activities],
        "nights": nights,
        "days": days,
        "travelers": travelers,
        "meal_tier": tier,
        "itemized_cost_usd": {
            "transit": transit_cost,
            "lodging": lodging_cost,
            "meals": meals_cost,
            "activities": activities_cost,
            "total": total_cost,
        },
        "max_budget_usd": round(float(max_budget_usd), 2),
        "budget_headroom_usd": headroom,
        "within_budget": total_cost <= max_budget_usd,
        "carbon_kg_co2e": {
            "transit_per_traveler": transit_co2_pp,
            "lodging_per_traveler": lodging_co2_pp,
            "activities_per_traveler": activities_co2_pp,
            "total_per_traveler": total_co2_pp,
            "total_group": total_co2_group,
            "max_per_traveler": round(float(max_co2_kg_per_traveler), 1),
        },
        "within_carbon_target": total_co2_pp <= max_co2_kg_per_traveler,
        "eco_score": eco_score,
        "has_indoor_activity": any(a["indoor"] for a in selected_activities),
        "all_step_free": bool(
            dest["step_free_core"]
            and route["step_free"]
            and stay["step_free"]
            and all(a["step_free"] for a in selected_activities)
        ),
    }

    if tool_context is not None:
        tool_context.state["last_budget_check"] = payload

    status_note = (
        f"Within budget (${total_cost:.2f} / ${max_budget_usd:.2f})."
        if payload["within_budget"]
        else f"Over budget by ${abs(headroom):.2f} (${total_cost:.2f} / ${max_budget_usd:.2f})."
    )
    return ok(
        payload,
        message=f"Verified synthetic plan totals. {status_note} Eco-score: {eco_score}/100.",
        source_ids=[dest_key, route["id"], stay["id"], *(a["id"] for a in selected_activities)],
    )


def submit_review_decision(
    tool_context: ToolContext,
    approved: bool,
    within_budget: bool,
    within_carbon_target: bool,
    within_transit_limit: bool,
    accessibility_checked: bool,
    weather_adapted: bool,
    score: int,
    blocking_issues: list[str] | None = None,
    suggestions: list[str] | None = None,
) -> dict[str, Any]:
    """Record the critic agent's audit verdict and escalate out of LoopAgent when approved.

    Guardrail: If `approved=True` is requested while the verified `last_budget_check` in session
    state is actually over budget, this tool overrides `approved` to `False` and appends a
    deterministic blocking issue.

    Args:
        tool_context: ADK tool context used to update review state and set `actions.escalate`.
        approved: True when the itinerary satisfies all blocking requirements.
        within_budget: Whether total cost is <= max_budget_usd.
        within_carbon_target: Whether carbon per traveler satisfies the target.
        within_transit_limit: Whether one-way travel time satisfies the limit.
        accessibility_checked: Whether mobility/step-free requirements were honored.
        weather_adapted: Whether high rain risk includes an indoor backup activity.
        score: Overall plan quality score between 0 and 100.
        blocking_issues: List of mandatory issues preventing approval.
        suggestions: Optional concrete recommendations for the planner's next iteration.

    Returns:
        Structured envelope containing the validated `ReviewVerdict` and `loop_terminated` boolean.
    """
    iteration = int(tool_context.state.get("review_iteration", 0)) + 1
    issues = list(blocking_issues or [])
    notes = list(suggestions or [])
    effective_within_budget = within_budget
    effective_approved = approved

    budget_check = tool_context.state.get("last_budget_check")
    if isinstance(budget_check, dict) and not budget_check.get("within_budget", False):
        effective_within_budget = False
        effective_approved = False
        over_by = abs(float(budget_check.get("budget_headroom_usd", 0.0)))
        guard_msg = (
            f"Deterministic audit override: verified itinerary exceeds budget by ${over_by:.2f}. "
            "Select a lower-cost stay, transit mode, meal tier, or closer destination."
        )
        if guard_msg not in issues:
            issues.insert(0, guard_msg)

    if issues:
        effective_approved = False

    verdict = ReviewVerdict(
        approved=effective_approved,
        iteration=iteration,
        within_budget=effective_within_budget,
        within_carbon_target=within_carbon_target,
        within_transit_limit=within_transit_limit,
        accessibility_checked=accessibility_checked,
        weather_adapted=weather_adapted,
        score=max(0, min(100, int(score))),
        blocking_issues=issues,
        suggestions=notes,
    )
    verdict_dict = verdict.model_dump()
    tool_context.state["review_iteration"] = iteration
    tool_context.state["critic_verdict"] = verdict_dict
    tool_context.state["plan_approved"] = verdict.approved
    tool_context.state["critic_feedback"] = (
        None
        if verdict.approved
        else {"iteration": iteration, "blocking_issues": issues, "suggestions": notes}
    )

    get_metrics_registry().inc(
        "critic.review.decisions",
        labels={"approved": str(verdict.approved).lower()},
    )

    if verdict.approved:
        tool_context.actions.escalate = True

    return ok(
        {"verdict": verdict_dict, "loop_terminated": verdict.approved},
        message=(
            f"Iteration {iteration}: plan APPROVED (score {verdict.score}/100); exiting refinement loop."
            if verdict.approved
            else f"Iteration {iteration}: revisions requested ({len(issues)} blocking issue(s))."
        ),
    )


def generate_packing_list(
    season: str = "autumn",
    rain_chance_pct: int = 30,
    activity_tags: list[str] | None = None,
    prefer_low_waste: bool = True,
) -> dict[str, Any]:
    """Build a compact, practical weekend packing checklist adapted to season and activities.

    Args:
        season: Travel season ("spring", "summer", "autumn", or "winter").
        rain_chance_pct: Expected rain probability (0 to 100).
        activity_tags: Tags for planned activities (e.g., ["hiking", "kayaking", "coffee"]).
        prefer_low_waste: Include zero-waste travel essentials when True.

    Returns:
        Structured envelope containing categorized and flat `items`.
    """
    season_key = season.strip().lower()
    if season_key not in ("spring", "summer", "autumn", "winter"):
        return err(
            error_code="INVALID_SEASON", message="season must be spring, summer, autumn, or winter."
        )
    tags = set(normalize_tags(activity_tags))

    essentials = ["Digital transit pass & ID", "Compact daypack", "Phone charger & battery bank"]
    if prefer_low_waste:
        essentials.extend(
            ["Reusable insulated water bottle", "Collapsible coffee tumbler", "Foldable tote bag"]
        )

    clothing_by_season = {
        "spring": ["Breathable base layers", "Light fleece mid-layer", "Comfortable walking shoes"],
        "summer": [
            "Sun hat & polarized sunglasses",
            "Reef-safe sunscreen",
            "Lightweight breathable layers",
        ],
        "autumn": [
            "Merino or fleece mid-layer",
            "Warm evening beanie",
            "All-weather walking shoes",
        ],
        "winter": [
            "Insulated outer jacket",
            "Thermal base layers",
            "Warm gloves, scarf & wool socks",
        ],
    }
    clothing = list(clothing_by_season[season_key])
    if rain_chance_pct >= 40:
        clothing.extend(
            ["Packable waterproof rain shell", "Water-resistant shoe layer / spare socks"]
        )

    gear: list[str] = []
    if "hiking" in tags or "snowshoeing" in tags:
        gear.extend(
            ["Trail footwear with grip", "Compact first-aid pouch", "Offline trail map downloaded"]
        )
    if "kayaking" in tags or "beaches" in tags:
        gear.extend(["Quick-dry top & sandals", "5L dry bag for electronics"])
    if "cycling" in tags:
        gear.extend(["Light windproof gloves", "Packable reflective strap"])
    if "stargazing" in tags:
        gear.extend(["Red-light headlamp", "Extra insulating layer for night viewing"])
    if "photography" in tags:
        gear.append("Microfiber lens cloth")

    all_items = [*essentials, *clothing, *gear]
    return ok(
        {
            "season": season_key,
            "rain_chance_pct": max(0, min(100, int(rain_chance_pct))),
            "categories": {"essentials": essentials, "clothing": clothing, "activity_gear": gear},
            "items": all_items,
        },
        message=f"Generated packing checklist with {len(all_items)} items.",
    )
