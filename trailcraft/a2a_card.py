"""Agent2Agent (A2A) protocol metadata card describing TrailCraft capabilities."""

from __future__ import annotations

from typing import Any

from trailcraft.config import Settings


def build_agent_card(settings: Settings) -> dict[str, Any]:
    """Generate an A2A-aligned discovery document published at `/.well-known/agent-card.json`."""
    base = settings.public_base_url.rstrip("/")
    return {
        "protocolVersion": "0.2.5",
        "name": "TrailCraft Sustainable Weekend Trip Concierge",
        "description": (
            "Multi-agent concierge that builds budget- and carbon-verified synthetic weekend "
            "itineraries using rail/bus/ferry/EV routes, eco-certified stays, weather-aware "
            "activities, cross-session memory, and versioned Markdown artifacts."
        ),
        "url": f"{base}/a2a",
        "version": settings.service_version,
        "documentationUrl": f"{base}/docs",
        "capabilities": {
            "streaming": True,
            "pushNotifications": False,
            "stateTransitionHistory": True,
        },
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain", "text/markdown", "application/json"],
        "skills": [
            {
                "id": "plan-eco-weekend",
                "name": "Plan Low-Carbon Weekend Trip",
                "description": (
                    "Validate trip constraints, run concurrent transit/lodging/weather research, "
                    "verify budget & kg CO2e inside a critic loop, and publish a Markdown artifact."
                ),
                "tags": ["travel", "sustainability", "budget", "synthetic"],
                "examples": [
                    "Plan a 2-night autumn eco weekend from Portland for 2 people under $650 with hiking and coffee."
                ],
            },
            {
                "id": "manage-preferences",
                "name": "Manage Traveler Preferences",
                "description": "Persist cross-session home city, budget cap, dietary, accessibility, and pace defaults.",
                "tags": ["memory", "preferences", "profile"],
                "examples": [
                    "Save my defaults: depart from Seattle, vegetarian diet, step-free access required, budget $700."
                ],
            },
            {
                "id": "manage-saved-trips",
                "name": "Manage Saved Itineraries",
                "description": "List, inspect, confirmation-save, or confirmation-delete stored synthetic trips.",
                "tags": ["storage", "artifacts", "hitl"],
                "examples": [
                    "Show my saved trips and load the latest Cedar Bay itinerary artifact."
                ],
            },
        ],
    }
