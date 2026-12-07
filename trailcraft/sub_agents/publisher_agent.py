"""Stage 4 publisher sub-agent emitting the packing checklist and versioned ADK artifact."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from trailcraft.prompts import publisher_instruction
from trailcraft.tools.planning_tools import generate_packing_list
from trailcraft.tools.trip_tools import publish_itinerary_artifact, save_trip_record


def build_publisher_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
) -> LlmAgent:
    """Create the publisher agent formatting the approved brief and storing its artifact."""
    return LlmAgent(
        name="booking_brief_publisher_agent",
        model=model,
        description="Generates packing list, publishes versioned Markdown itinerary artifact, and summarizes citations.",
        instruction=publisher_instruction,
        tools=[generate_packing_list, publish_itinerary_artifact, save_trip_record],
        output_key="final_trip_brief",
        generate_content_config=generate_content_config,
    )
