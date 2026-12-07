"""Stage 3 producer-critic LoopAgent enforcing budget, carbon, weather, and access constraints."""

from __future__ import annotations

from google.adk.agents import LlmAgent, LoopAgent
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from trailcraft.prompts import itinerary_planner_instruction, plan_critic_instruction
from trailcraft.tools.catalog_tools import search_lodging_and_activities
from trailcraft.tools.planning_tools import (
    calculate_trip_budget_and_carbon,
    submit_review_decision,
)


def build_refinement_loop_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
    *,
    max_iterations: int = 3,
) -> LoopAgent:
    """Create bounded LoopAgent iterating between itinerary planner and sustainability critic."""
    itinerary_planner_agent = LlmAgent(
        name="itinerary_planner_agent",
        model=model,
        description="Synthesizes research into a verified itinerary draft and addresses critic notes.",
        instruction=itinerary_planner_instruction,
        tools=[calculate_trip_budget_and_carbon, search_lodging_and_activities],
        include_contents="none",
        output_key="draft_itinerary",
        generate_content_config=generate_content_config,
    )
    plan_critic_agent = LlmAgent(
        name="plan_critic_agent",
        model=model,
        description="Audits verified draft constraints and escalates to stop iteration on approval.",
        instruction=plan_critic_instruction,
        tools=[submit_review_decision],
        include_contents="none",
        output_key="critic_summary",
        generate_content_config=generate_content_config,
    )
    return LoopAgent(
        name="refinement_loop_agent",
        description="Bounded planner-critic self-correction loop enforcing trip constraints.",
        sub_agents=[itinerary_planner_agent, plan_critic_agent],
        max_iterations=max_iterations,
    )
