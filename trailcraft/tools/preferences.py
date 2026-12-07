"""ADK tools managing cross-session traveler preferences under the `user:` state scope."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from trailcraft.schemas import UserPreferences
from trailcraft.tools.common import err, normalize_tags, ok

_PREF_FIELDS = tuple(UserPreferences.model_fields.keys())


def get_user_preferences(tool_context: ToolContext) -> dict[str, Any]:
    """Read the user's saved cross-session travel preferences with schema defaults.

    Args:
        tool_context: ADK invocation context providing access to `user:` state.

    Returns:
        Structured envelope containing the merged `preferences` object and `customized_fields`.
    """
    raw: dict[str, Any] = {}
    customized: list[str] = []
    for field in _PREF_FIELDS:
        scoped_key = f"user:{field}"
        if scoped_key in tool_context.state:
            raw[field] = tool_context.state[scoped_key]
            customized.append(field)
    prefs = UserPreferences.model_validate(raw)
    return ok(
        {"preferences": prefs.model_dump(), "customized_fields": customized},
        message="Loaded cross-session user preferences.",
    )


def update_user_preferences(
    tool_context: ToolContext,
    home_city: str = "",
    default_budget_usd: float = -1.0,
    budget_tier: str = "",
    max_transit_hours: float = -1.0,
    prefer_low_carbon: bool | None = None,
    pace: str = "",
    dietary_notes: list[str] | None = None,
    accessibility_needs: list[str] | None = None,
    interests: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and persist one or more traveler defaults in cross-session `user:` state.

    Only arguments explicitly supplied (non-empty strings, non-negative numbers, or non-None
    booleans/lists) overwrite existing saved preferences.

    Args:
        tool_context: ADK invocation context backing durable `user:` scoped state.
        home_city: Default departure city (e.g., "Portland", "Seattle", "Denver").
        default_budget_usd: Default hard total trip ceiling in USD (100 to 10000).
        budget_tier: One of "shoestring", "moderate", or "comfort".
        max_transit_hours: Preferred one-way transit duration cap in hours (1 to 16).
        prefer_low_carbon: Whether rail/bus/ferry/EV should be prioritized over regional flights.
        pace: Preferred daily itinerary tempo: "relaxed", "balanced", or "active".
        dietary_notes: Dietary preferences (e.g., ["vegetarian", "gluten_free"]).
        accessibility_needs: Mobility or sensory requirements (e.g., ["step_free"]).
        interests: Favorite weekend activities (e.g., ["hiking", "coffee", "kayaking"]).

    Returns:
        Structured envelope containing updated `preferences` and the list of `updated_fields`.
    """
    current: dict[str, Any] = {
        field: tool_context.state[f"user:{field}"]
        for field in _PREF_FIELDS
        if f"user:{field}" in tool_context.state
    }
    updates: dict[str, Any] = {}
    if home_city.strip():
        updates["home_city"] = home_city.strip()
    if default_budget_usd >= 0:
        updates["default_budget_usd"] = round(float(default_budget_usd), 2)
    if budget_tier.strip():
        updates["budget_tier"] = budget_tier.strip().lower()
    if max_transit_hours >= 0:
        updates["max_transit_hours"] = round(float(max_transit_hours), 1)
    if prefer_low_carbon is not None:
        updates["prefer_low_carbon"] = bool(prefer_low_carbon)
    if pace.strip():
        updates["pace"] = pace.strip().lower()
    if dietary_notes is not None:
        updates["dietary_notes"] = normalize_tags(dietary_notes)
    if accessibility_needs is not None:
        updates["accessibility_needs"] = normalize_tags(accessibility_needs)
    if interests is not None:
        updates["interests"] = normalize_tags(interests)

    if not updates:
        return err(
            error_code="NO_UPDATES_PROVIDED",
            message="Provide at least one preference field to update.",
        )

    merged = {**current, **updates}
    try:
        validated = UserPreferences.model_validate(merged)
    except ValidationError as exc:
        return err(
            error_code="INVALID_PREFERENCE",
            message="One or more preference values failed schema validation.",
            data={"validation_errors": exc.errors(include_url=False)},
        )

    validated_dump = validated.model_dump()
    for field in updates:
        tool_context.state[f"user:{field}"] = validated_dump[field]

    return ok(
        {"preferences": validated_dump, "updated_fields": sorted(updates.keys())},
        message=f"Saved updated preferences: {', '.join(sorted(updates.keys()))}.",
    )
