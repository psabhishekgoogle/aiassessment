"""Sub-agent managing cross-session traveler defaults (`user:` state scope)."""

from __future__ import annotations

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from trailcraft.tools.preferences import get_user_preferences, update_user_preferences


def build_preference_agent(
    model: str | BaseLlm,
    generate_content_config: types.GenerateContentConfig,
) -> LlmAgent:
    """Create the specialist agent that reads and updates durable user travel profiles."""
    return LlmAgent(
        name="preference_agent",
        model=model,
        description=(
            "Reads or updates the traveler's cross-session default preferences: home city, "
            "budget ceiling, budget tier, max transit hours, low-carbon setting, pace, dietary "
            "notes, accessibility requirements, and favorite interests."
        ),
        instruction=(
            "You manage the traveler's cross-session defaults stored in ADK `user:` state.\n"
            "- Call `update_user_preferences` whenever the user specifies new defaults.\n"
            "- Call `get_user_preferences` when the user asks what is currently saved.\n"
            "- If validation fails, clearly explain the allowed value range or options.\n"
            "- Confirm saved changes concisely in a bullet list and remind the user they apply "
            "to future trips and sessions."
        ),
        tools=[get_user_preferences, update_user_preferences],
        generate_content_config=generate_content_config,
    )
