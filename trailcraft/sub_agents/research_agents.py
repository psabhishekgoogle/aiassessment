"""Intake normalization agent (structured output_schema) and ParallelAgent research fan-out."""

from __future__ import annotations

from typing import Any

from google.adk.agents import LlmAgent, ParallelAgent
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from trailcraft.prompts import (
    intake_validator_instruction,
    lodging_research_instruction,
    transit_research_instruction,
    weather_research_instruction,
)
from trailcraft.schemas import TripBrief
from trailcraft.tools.catalog_tools import (
    compare_transit_options,
    get_weather_advisory,
    search_destinations,
    search_lodging_and_activities,
)


def build_intake_validator_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
) -> LlmAgent:
    """Create Stage 1 agent translating free-form requests into a strict `TripBrief`."""
    return LlmAgent(
        name="intake_validator_agent",
        model=model,
        description="Normalizes trip planning requests and saved defaults into a TripBrief schema.",
        instruction=intake_validator_instruction,
        output_schema=TripBrief,
        output_key="trip_brief",
        generate_content_config=generate_content_config,
    )


def build_parallel_research_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
    *,
    mcp_toolset: Any | None = None,
) -> ParallelAgent:
    """Create Stage 2 ParallelAgent dispatching transit, lodging/activity, and weather research."""
    transit_tools: list[Any] = [search_destinations, compare_transit_options]
    lodging_tools: list[Any] = [search_destinations, search_lodging_and_activities]
    if mcp_toolset is not None:
        transit_tools.append(mcp_toolset)
        lodging_tools.append(mcp_toolset)

    transit_carbon_agent = LlmAgent(
        name="transit_carbon_agent",
        model=model,
        description="Compares low-carbon synthetic transit routes, durations, fares, and emissions.",
        instruction=transit_research_instruction,
        tools=transit_tools,
        include_contents="none",
        output_key="transit_options",
        generate_content_config=generate_content_config,
    )
    lodging_activity_agent = LlmAgent(
        name="lodging_activity_agent",
        model=model,
        description="Curates eco-certified lodgings and matched local activities from the catalog.",
        instruction=lodging_research_instruction,
        tools=lodging_tools,
        include_contents="none",
        output_key="local_options",
        generate_content_config=generate_content_config,
    )
    weather_advisory_agent = LlmAgent(
        name="weather_advisory_agent",
        model=model,
        description="Checks seasonal synthetic weather advisories and indoor backup recommendations.",
        instruction=weather_research_instruction,
        tools=[search_destinations, get_weather_advisory],
        include_contents="none",
        output_key="weather_brief",
        generate_content_config=generate_content_config,
    )

    return ParallelAgent(
        name="parallel_research_agent",
        description="Concurrently analyzes transit/carbon, eco-lodging/activities, and seasonal weather.",
        sub_agents=[transit_carbon_agent, lodging_activity_agent, weather_advisory_agent],
    )
