"""ADK artifact publishing and HITL-gated SQLite saved-trip tools."""

from __future__ import annotations

import threading
from typing import Any

from google.adk.tools.tool_context import ToolContext
from google.genai import types

from trailcraft.config import get_settings
from trailcraft.data.catalog import DESTINATIONS
from trailcraft.observability.guardrails import check_tool_confirmation_policy
from trailcraft.storage.trip_store import SqliteTripStore
from trailcraft.tools.common import err, ok, slugify

_STORE_LOCK = threading.Lock()
_TRIP_STORE: SqliteTripStore | None = None


def set_trip_store(store: SqliteTripStore | None) -> None:
    """Inject a custom SqliteTripStore instance (used by runtime startup and tests)."""
    global _TRIP_STORE
    with _STORE_LOCK:
        _TRIP_STORE = store


def get_trip_store() -> SqliteTripStore:
    """Return the active SqliteTripStore, initializing lazily from Settings if unset."""
    global _TRIP_STORE
    with _STORE_LOCK:
        if _TRIP_STORE is None:
            settings = get_settings()
            settings.ensure_data_dir()
            _TRIP_STORE = SqliteTripStore(settings.trips_db_path)
        return _TRIP_STORE


async def publish_itinerary_artifact(
    tool_context: ToolContext,
    destination_id: str,
    title: str,
    markdown_body: str,
) -> dict[str, Any]:
    """Save a formatted Markdown itinerary brief as a versioned ADK artifact.

    Stores large itinerary documents outside chat history and records the generated filename
    in session state under `last_artifact_filename`.

    Args:
        tool_context: ADK tool context bound to the active ArtifactService.
        destination_id: Destination slug used to form a clean filename.
        title: Human-readable report title.
        markdown_body: Full Markdown itinerary document.

    Returns:
        Structured envelope containing `filename`, `version`, and `bytes_written`.
    """
    body = markdown_body.strip()
    if len(body) < 20:
        return err(
            error_code="ARTIFACT_TOO_SHORT",
            message="markdown_body must contain at least 20 characters of itinerary content.",
        )

    filename = f"itinerary-{slugify(destination_id, fallback='trip')}.md"
    document = (
        f"# {title.strip() or 'TrailCraft Synthetic Itinerary'}\n\n"
        "> *Synthetic Demo Notice: All destinations, prices, transit times, emissions, and weather "
        "in this report originate from TrailCraft's fictional sample catalog.*\n\n"
        f"{body}\n"
    )
    part = types.Part.from_bytes(data=document.encode("utf-8"), mime_type="text/markdown")
    version = await tool_context.save_artifact(
        filename=filename,
        artifact=part,
        custom_metadata={"destination_id": destination_id, "synthetic": True},
    )
    tool_context.state["last_artifact_filename"] = filename
    tool_context.state["last_artifact_version"] = version
    return ok(
        {
            "filename": filename,
            "version": version,
            "bytes_written": len(document.encode("utf-8")),
            "mime_type": "text/markdown",
        },
        message=f"Saved versioned itinerary artifact '{filename}' (v{version}).",
        source_ids=[filename],
    )


def save_trip_record(
    tool_context: ToolContext,
    title: str,
    destination_id: str,
    origin_city: str,
    season: str,
    nights: int,
    travelers: int,
    transit_mode: str,
    lodging_id: str,
    activity_ids: list[str],
    total_cost_usd: float,
    max_budget_usd: float,
    total_co2_kg: float,
    eco_score: int,
    summary_markdown: str,
    trip_id: str = "",
    confirmed: bool = False,
) -> dict[str, Any]:
    """Persist a finalized synthetic trip itinerary for the current user (confirmation-gated).

    This write operation is idempotent when the same `trip_id` (or destination/season pair) is
    provided and requires explicit user confirmation (`confirmed=True`).

    Args:
        tool_context: ADK tool context providing the owning `user_id` and artifact link.
        title: Trip display title.
        destination_id: Synthetic destination identifier.
        origin_city: Departure city.
        season: Season ("spring", "summer", "autumn", or "winter").
        nights: Overnight stays (1 to 7).
        travelers: Group size (1 to 8).
        transit_mode: Selected transit mode.
        lodging_id: Selected lodging identifier.
        activity_ids: Selected activity identifiers.
        total_cost_usd: Verified total group cost in USD.
        max_budget_usd: Budget ceiling in USD.
        total_co2_kg: Verified total group emissions in kg CO2e.
        eco_score: Sustainability score (0 to 100).
        summary_markdown: Brief Markdown summary stored with the record.
        trip_id: Optional deterministic ID for idempotent updates.
        confirmed: Must be True only after the user explicitly confirms saving the trip.

    Returns:
        Structured envelope with `trip` and `created` (True if inserted, False if updated),
        or `status="confirmation_required"` when `confirmed` is False.
    """
    gate = check_tool_confirmation_policy(
        "save_trip_record",
        {
            "title": title,
            "destination_id": destination_id,
            "total_cost_usd": total_cost_usd,
            "confirmed": confirmed,
        },
    )
    if gate is not None:
        return gate

    dest_key = destination_id.strip().lower()
    if dest_key not in DESTINATIONS:
        return err(
            error_code="UNKNOWN_DESTINATION",
            message=f"Destination '{destination_id}' is not in the synthetic catalog.",
        )

    user_id = getattr(tool_context, "user_id", None) or "demo-user"
    resolved_id = slugify(trip_id) if trip_id.strip() else slugify(f"{dest_key}-{season}-{nights}n")
    artifact_name = tool_context.state.get("last_artifact_filename")

    record, created = get_trip_store().upsert(
        {
            "trip_id": resolved_id,
            "user_id": user_id,
            "title": title.strip(),
            "destination_id": dest_key,
            "destination_name": DESTINATIONS[dest_key]["name"],
            "origin_city": origin_city.strip(),
            "season": season.strip().lower(),
            "nights": nights,
            "travelers": travelers,
            "transit_mode": transit_mode.strip().lower(),
            "lodging_id": lodging_id.strip(),
            "activity_ids": activity_ids,
            "total_cost_usd": round(float(total_cost_usd), 2),
            "max_budget_usd": round(float(max_budget_usd), 2),
            "total_co2_kg": round(float(total_co2_kg), 1),
            "eco_score": max(0, min(100, int(eco_score))),
            "artifact_filename": str(artifact_name) if artifact_name else None,
            "summary_markdown": summary_markdown.strip(),
        }
    )
    action_word = "Saved new" if created else "Updated existing"
    return ok(
        {"trip": record.model_dump(), "created": created},
        message=f"{action_word} synthetic trip '{record.trip_id}'.",
        source_ids=[record.trip_id],
    )


def list_saved_trips(tool_context: ToolContext, limit: int = 10) -> dict[str, Any]:
    """List synthetic trips saved by the current user.

    Args:
        tool_context: ADK tool context providing the scoped `user_id`.
        limit: Maximum number of records returned (1 to 50).

    Returns:
        Structured envelope with compact `trips` metadata list.
    """
    user_id = getattr(tool_context, "user_id", None) or "demo-user"
    records = get_trip_store().list_for_user(user_id=user_id, limit=max(1, min(limit, 50)))
    summaries = [
        {
            "trip_id": r.trip_id,
            "title": r.title,
            "destination_name": r.destination_name,
            "season": r.season,
            "nights": r.nights,
            "travelers": r.travelers,
            "transit_mode": r.transit_mode,
            "total_cost_usd": r.total_cost_usd,
            "total_co2_kg": r.total_co2_kg,
            "eco_score": r.eco_score,
            "artifact_filename": r.artifact_filename,
            "updated_at": r.updated_at,
        }
        for r in records
    ]
    return ok(
        {"count": len(summaries), "trips": summaries},
        message=f"Retrieved {len(summaries)} saved trip(s).",
        source_ids=[r.trip_id for r in records],
    )


def get_saved_trip(tool_context: ToolContext, trip_id: str) -> dict[str, Any]:
    """Fetch complete details for one saved synthetic trip owned by the current user.

    Args:
        tool_context: ADK tool context providing the scoped `user_id`.
        trip_id: Unique saved trip slug.

    Returns:
        Structured envelope with the full `trip` record or `TRIP_NOT_FOUND`.
    """
    user_id = getattr(tool_context, "user_id", None) or "demo-user"
    record = get_trip_store().get(user_id=user_id, trip_id=trip_id.strip())
    if record is None:
        return err(
            error_code="TRIP_NOT_FOUND",
            message=f"No saved trip found with trip_id '{trip_id}'.",
        )
    return ok(
        {"trip": record.model_dump()},
        message=f"Loaded saved trip '{record.trip_id}'.",
        source_ids=[record.trip_id],
    )


def delete_saved_trip(
    tool_context: ToolContext,
    trip_id: str,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Delete a saved synthetic trip owned by the current user (confirmation-gated).

    Args:
        tool_context: ADK tool context providing the scoped `user_id`.
        trip_id: Saved trip identifier to remove.
        confirmed: Must be True only after explicit user confirmation.

    Returns:
        Structured envelope indicating deletion status or requesting confirmation.
    """
    gate = check_tool_confirmation_policy(
        "delete_saved_trip", {"trip_id": trip_id, "confirmed": confirmed}
    )
    if gate is not None:
        return gate

    user_id = getattr(tool_context, "user_id", None) or "demo-user"
    deleted = get_trip_store().delete(user_id=user_id, trip_id=trip_id.strip())
    if not deleted:
        return err(
            error_code="TRIP_NOT_FOUND",
            message=f"No saved trip found with trip_id '{trip_id}' to delete.",
        )
    return ok(
        {"trip_id": trip_id.strip(), "deleted": True},
        message=f"Deleted saved trip '{trip_id.strip()}'.",
    )
