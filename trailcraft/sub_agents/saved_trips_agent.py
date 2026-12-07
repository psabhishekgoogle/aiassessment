"""Sub-agent managing persisted synthetic trips, artifacts, and cross-session memory lookup."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.tools import load_artifacts, load_memory
from google.genai import types

from trailcraft.tools.trip_tools import (
    delete_saved_trip,
    get_saved_trip,
    list_saved_trips,
    save_trip_record,
)


def build_saved_trips_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
) -> LlmAgent:
    """Create the specialist handling saved SQLite trips, versioned artifacts, and memory search."""
    return LlmAgent(
        name="saved_trips_agent",
        model=model,
        description=(
            "Lists, retrieves, loads saved Markdown artifacts for, confirmation-saves, or "
            "confirmation-deletes the user's synthetic saved trips, and recalls past trip memories."
        ),
        instruction=(
            "You help travelers manage their saved synthetic trips and retrieve earlier artifacts or memories.\n"
            "- Use `list_saved_trips` / `get_saved_trip` to browse durable SQLite records.\n"
            "- Use `load_artifacts` if the user wants to read a stored Markdown itinerary artifact.\n"
            "- Use `load_memory` when recalling facts or prior weekend discussions from earlier sessions.\n"
            "- Mutating tools (`save_trip_record`, `delete_saved_trip`) are confirmation-gated: "
            "NEVER pass `confirmed=True` unless the user has explicitly confirmed that exact action "
            "in the conversation. If a tool returns `status='confirmation_required'`, present the "
            "action summary clearly and wait for the user's yes/confirm reply."
        ),
        tools=[
            list_saved_trips,
            get_saved_trip,
            save_trip_record,
            delete_saved_trip,
            load_artifacts,
            load_memory,
        ],
        generate_content_config=generate_content_config,
    )
