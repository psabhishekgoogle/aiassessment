"""Unit tests covering ADK tool schemas, validation errors, arithmetic, artifacts, and HITL gates."""

from __future__ import annotations

import asyncio

from google.adk.tools import FunctionTool
from tests.conftest import FakeToolContext
from trailcraft.config import Settings
from trailcraft.tools import (
    calculate_trip_budget_and_carbon,
    compare_transit_options,
    delete_saved_trip,
    generate_packing_list,
    get_saved_trip,
    get_user_preferences,
    get_weather_advisory,
    list_saved_trips,
    publish_itinerary_artifact,
    save_trip_record,
    search_destinations,
    search_lodging_and_activities,
    submit_review_decision,
    update_user_preferences,
)


def test_all_function_tools_export_valid_adk_declarations() -> None:
    tools = [
        get_user_preferences,
        update_user_preferences,
        search_destinations,
        compare_transit_options,
        search_lodging_and_activities,
        get_weather_advisory,
        calculate_trip_budget_and_carbon,
        submit_review_decision,
        generate_packing_list,
        publish_itinerary_artifact,
        save_trip_record,
        list_saved_trips,
        get_saved_trip,
        delete_saved_trip,
    ]
    for fn in tools:
        decl = FunctionTool(fn)._get_declaration()
        assert decl is not None, f"Missing declaration for {fn.__name__}"
        assert decl.name == fn.__name__
        assert decl.description


def test_search_destinations_filters_and_fallback_city() -> None:
    res = search_destinations(
        origin_city="Portland",
        interests=["hiking", "kayaking", "coffee"],
        step_free_only=True,
        limit=3,
    )
    assert res["status"] == "success"
    assert res["data"]["synthetic_dataset"] is True
    assert all(d["step_free_core"] for d in res["data"]["destinations"])
    assert "pinecrest" not in {d["id"] for d in res["data"]["destinations"]}
    assert res["data"]["destinations"][0]["id"] == "cedar-bay"

    fallback = search_destinations(origin_city="Austin", query="riverbend")
    assert fallback["status"] == "success"
    assert fallback["data"]["destinations"][0]["distance_source"] == "synthetic_distance_estimate"

    empty = search_destinations(origin_city="Portland", query="nonexistent-planet")
    assert empty["status"] == "error"
    assert empty["error_code"] == "NO_DESTINATIONS_MATCH"
    assert empty["recoverable"] is True


def test_compare_transit_ranks_low_carbon_first_and_validates_inputs() -> None:
    res = compare_transit_options("Portland", "sunmeadow", travelers=2, prefer_low_carbon=True)
    assert res["status"] == "success"
    routes = res["data"]["routes"]
    assert routes[0]["is_low_carbon"] is True
    assert routes[0]["co2_savings_vs_flight_pct"] > 70.0
    assert res["data"]["flight_baseline_co2_kg_per_traveler"] is not None

    bad_dest = compare_transit_options("Portland", "unknown-city")
    assert bad_dest["status"] == "error"
    assert bad_dest["error_code"] == "UNKNOWN_DESTINATION"

    bad_group = compare_transit_options("Portland", "cedar-bay", travelers=20)
    assert bad_group["status"] == "error"
    assert bad_group["error_code"] == "INVALID_TRAVELERS"


def test_lodging_activities_and_weather_tools() -> None:
    local = search_lodging_and_activities(
        "cedar-bay", max_nightly_usd=150.0, step_free_only=True, indoor_only=True
    )
    assert local["status"] == "success"
    assert len(local["data"]["lodgings"]) == 1
    assert local["data"]["lodgings"][0]["id"] == "stay-cb-01"
    assert all(a["step_free"] and a["indoor"] for a in local["data"]["activities"])

    wx = get_weather_advisory("cedar-bay", "winter")
    assert wx["status"] == "success"
    assert wx["data"]["indoor_backup_recommended"] is True

    bad_wx = get_weather_advisory("cedar-bay", "monsoon")
    assert bad_wx["status"] == "error"
    assert bad_wx["error_code"] == "INVALID_SEASON"


def test_budget_calculator_and_critic_deterministic_override(tool_ctx: FakeToolContext) -> None:
    over = calculate_trip_budget_and_carbon(
        origin_city="Portland",
        destination_id="cedar-bay",
        transit_mode="rail",
        lodging_id="stay-cb-02",
        activity_ids=["act-cb-01", "act-cb-02", "act-cb-03"],
        nights=2,
        travelers=2,
        meal_tier="comfort",
        max_budget_usd=450.0,
        tool_context=tool_ctx,  # type: ignore[arg-type]
    )
    assert over["status"] == "success"
    assert over["data"]["within_budget"] is False
    assert "last_budget_check" in tool_ctx.state

    # Even if an LLM erroneously attempts approved=True, submit_review_decision overrides it.
    rejected = submit_review_decision(
        tool_context=tool_ctx,  # type: ignore[arg-type]
        approved=True,
        within_budget=True,
        within_carbon_target=True,
        within_transit_limit=True,
        accessibility_checked=True,
        weather_adapted=True,
        score=90,
    )
    assert rejected["data"]["verdict"]["approved"] is False
    assert rejected["data"]["loop_terminated"] is False
    assert tool_ctx.actions.escalate is False
    assert tool_ctx.state["review_iteration"] == 1

    ok_calc = calculate_trip_budget_and_carbon(
        origin_city="Portland",
        destination_id="cedar-bay",
        transit_mode="electric_bus",
        lodging_id="stay-cb-01",
        activity_ids=["act-cb-01", "act-cb-04"],
        nights=2,
        travelers=2,
        meal_tier="shoestring",
        max_budget_usd=650.0,
        tool_context=tool_ctx,  # type: ignore[arg-type]
    )
    assert ok_calc["data"]["within_budget"] is True
    assert ok_calc["data"]["has_indoor_activity"] is True

    approved = submit_review_decision(
        tool_context=tool_ctx,  # type: ignore[arg-type]
        approved=True,
        within_budget=True,
        within_carbon_target=True,
        within_transit_limit=True,
        accessibility_checked=True,
        weather_adapted=True,
        score=88,
    )
    assert approved["data"]["verdict"]["approved"] is True
    assert approved["data"]["loop_terminated"] is True
    assert tool_ctx.actions.escalate is True
    assert tool_ctx.state["plan_approved"] is True


def test_budget_calculator_rejects_mismatched_catalog_ids() -> None:
    res = calculate_trip_budget_and_carbon(
        origin_city="Portland",
        destination_id="cedar-bay",
        transit_mode="rail",
        lodging_id="stay-rb-01",
        activity_ids=["act-cb-01"],
    )
    assert res["status"] == "error"
    assert res["error_code"] == "INVALID_LODGING"


def test_preferences_read_update_and_validation(tool_ctx: FakeToolContext) -> None:
    initial = get_user_preferences(tool_ctx)  # type: ignore[arg-type]
    assert initial["data"]["preferences"]["home_city"] == "Portland"
    assert initial["data"]["customized_fields"] == []

    updated = update_user_preferences(
        tool_ctx,  # type: ignore[arg-type]
        home_city="Seattle",
        default_budget_usd=720.0,
        pace="relaxed",
        dietary_notes=["Vegetarian", "Gluten-Free"],
        accessibility_needs=["Step-Free"],
    )
    assert updated["status"] == "success"
    assert tool_ctx.state["user:home_city"] == "Seattle"
    assert tool_ctx.state["user:dietary_notes"] == ["vegetarian", "gluten_free"]

    invalid = update_user_preferences(tool_ctx, default_budget_usd=5.0)  # type: ignore[arg-type]
    assert invalid["status"] == "error"
    assert invalid["error_code"] == "INVALID_PREFERENCE"


def test_artifact_publishing_and_confirmation_gated_trip_crud(
    isolated_settings: Settings,
    tool_ctx: FakeToolContext,
) -> None:
    art = asyncio.run(
        publish_itinerary_artifact(
            tool_ctx,  # type: ignore[arg-type]
            destination_id="cedar-bay",
            title="Cedar Bay Eco Weekend",
            markdown_body="Day 1: Arrive by rail and visit the cedar marsh boardwalk and roastery.",
        )
    )
    assert art["status"] == "success"
    assert art["data"]["filename"] == "itinerary-cedar-bay.md"
    assert art["data"]["version"] == 0
    assert tool_ctx.state["last_artifact_filename"] == "itinerary-cedar-bay.md"

    common_kwargs = {
        "tool_context": tool_ctx,
        "title": "Cedar Bay Eco Weekend",
        "destination_id": "cedar-bay",
        "origin_city": "Portland",
        "season": "autumn",
        "nights": 2,
        "travelers": 2,
        "transit_mode": "rail",
        "lodging_id": "stay-cb-01",
        "activity_ids": ["act-cb-01", "act-cb-03"],
        "total_cost_usd": 560.0,
        "max_budget_usd": 650.0,
        "total_co2_kg": 34.2,
        "eco_score": 89,
        "summary_markdown": "Two-night rail getaway to synthetic Cedar Bay.",
    }
    paused = save_trip_record(**common_kwargs, confirmed=False)  # type: ignore[arg-type]
    assert paused["status"] == "confirmation_required"

    created = save_trip_record(**common_kwargs, confirmed=True)  # type: ignore[arg-type]
    assert created["status"] == "success"
    assert created["data"]["created"] is True
    trip_id = created["data"]["trip"]["trip_id"]
    assert created["data"]["trip"]["artifact_filename"] == "itinerary-cedar-bay.md"

    updated = save_trip_record(**common_kwargs, trip_id=trip_id, confirmed=True)  # type: ignore[arg-type]
    assert updated["data"]["created"] is False

    listed = list_saved_trips(tool_ctx)  # type: ignore[arg-type]
    assert listed["data"]["count"] == 1
    assert get_saved_trip(tool_ctx, trip_id)["status"] == "success"  # type: ignore[arg-type]

    del_paused = delete_saved_trip(tool_ctx, trip_id, confirmed=False)  # type: ignore[arg-type]
    assert del_paused["status"] == "confirmation_required"

    deleted = delete_saved_trip(tool_ctx, trip_id, confirmed=True)  # type: ignore[arg-type]
    assert deleted["status"] == "success"
    assert list_saved_trips(tool_ctx)["data"]["count"] == 0


def test_generate_packing_list_adapts_to_rain_and_gear() -> None:
    res = generate_packing_list(
        season="autumn",
        rain_chance_pct=70,
        activity_tags=["hiking", "kayaking"],
        prefer_low_waste=True,
    )
    assert res["status"] == "success"
    joined = " ".join(res["data"]["items"]).lower()
    assert "rain shell" in joined
    assert "dry bag" in joined
    assert "reusable insulated water bottle" in joined
