"""Strict Pydantic v2 schemas for agent I/O, session state, persistence, and HTTP APIs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Season = Literal["spring", "summer", "autumn", "winter"]
Pace = Literal["relaxed", "balanced", "active"]
TransitMode = Literal["rail", "electric_bus", "ev_carshare", "ferry_rail", "regional_flight"]
BudgetTier = Literal["shoestring", "moderate", "comfort"]


class UserPreferences(BaseModel):
    """Cross-session user profile stored under the ADK `user:` state namespace."""

    model_config = ConfigDict(extra="ignore")

    home_city: str = Field(default="Portland", min_length=2, max_length=60)
    default_budget_usd: float = Field(default=650.0, ge=100.0, le=10000.0)
    budget_tier: BudgetTier = "moderate"
    max_transit_hours: float = Field(default=5.0, ge=1.0, le=16.0)
    prefer_low_carbon: bool = True
    pace: Pace = "balanced"
    dietary_notes: list[str] = Field(default_factory=list)
    accessibility_needs: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=lambda: ["hiking", "local_food"])


class TripBrief(BaseModel):
    """Normalized planning brief emitted by intake_validator_agent via output_schema."""

    origin_city: str = Field(..., min_length=2, max_length=60, description="Departure city.")
    destination_query: str = Field(
        default="",
        max_length=80,
        description="Requested destination name/ID, or empty string if open to recommendations.",
    )
    season: Season = Field(default="autumn", description="Target travel season.")
    nights: int = Field(default=2, ge=1, le=7, description="Number of overnight stays.")
    travelers: int = Field(default=2, ge=1, le=8, description="Number of travelers in the group.")
    max_budget_usd: float = Field(
        default=650.0, ge=100.0, le=10000.0, description="Hard total trip budget ceiling in USD."
    )
    max_transit_hours: float = Field(
        default=5.0, ge=1.0, le=16.0, description="Maximum preferred one-way transit time."
    )
    max_co2_kg_per_traveler: float = Field(
        default=60.0,
        ge=5.0,
        le=1000.0,
        description="Target round-trip carbon ceiling per traveler in kg CO2e.",
    )
    prefer_low_carbon: bool = Field(
        default=True, description="Prioritize rail, electric bus, ferry, or EV over flights."
    )
    pace: Pace = Field(default="balanced", description="Preferred daily schedule intensity.")
    interests: list[str] = Field(
        default_factory=lambda: ["hiking", "coffee"],
        description="Normalized traveler interests.",
    )
    dietary_notes: list[str] = Field(default_factory=list)
    accessibility_needs: list[str] = Field(default_factory=list)
    clarification_assumptions: list[str] = Field(
        default_factory=list,
        description="Explicit defaults applied when the user omitted optional details.",
    )


class ReviewVerdict(BaseModel):
    """Structured QA decision recorded during the LoopAgent critic phase."""

    approved: bool
    iteration: int = Field(..., ge=1, le=10)
    within_budget: bool
    within_carbon_target: bool
    within_transit_limit: bool
    accessibility_checked: bool
    weather_adapted: bool
    score: int = Field(..., ge=0, le=100)
    blocking_issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class SavedTripRecord(BaseModel):
    """Durable synthetic trip saved in SQLite scoped by user_id."""

    trip_id: str = Field(..., min_length=3, max_length=64)
    user_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=3, max_length=120)
    destination_id: str = Field(..., min_length=2, max_length=64)
    destination_name: str = Field(..., min_length=2, max_length=80)
    origin_city: str = Field(..., min_length=2, max_length=60)
    season: Season
    nights: int = Field(..., ge=1, le=7)
    travelers: int = Field(..., ge=1, le=8)
    transit_mode: str = Field(..., min_length=2, max_length=40)
    lodging_id: str = Field(..., min_length=2, max_length=64)
    activity_ids: list[str] = Field(default_factory=list)
    total_cost_usd: float = Field(..., ge=0.0)
    max_budget_usd: float = Field(..., ge=0.0)
    total_co2_kg: float = Field(..., ge=0.0)
    eco_score: int = Field(..., ge=0, le=100)
    artifact_filename: str | None = None
    summary_markdown: str = Field(..., min_length=10)
    created_at: str
    updated_at: str


class ToolEnvelope(BaseModel):
    """Uniform structured tool response contract enforced across all function tools."""

    status: Literal["success", "error", "confirmation_required"]
    data: dict[str, Any] = Field(default_factory=dict)
    message: str
    error_code: str | None = None
    recoverable: bool = True
    source_ids: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """Inbound HTTP chat payload."""

    user_id: str = Field(
        default="demo-user", min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$"
    )
    session_id: str | None = Field(
        default=None, min_length=1, max_length=96, pattern=r"^[a-zA-Z0-9._-]+$"
    )
    message: str = Field(..., min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be blank.")
        return cleaned


class ChatResponse(BaseModel):
    """Outbound HTTP chat response including correlation trace metadata."""

    session_id: str
    user_id: str
    trace_id: str
    reply: str
    events_count: int
    agents_invoked: list[str] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)
    metrics_snapshot: dict[str, Any] = Field(default_factory=dict)


class DemoPlanResponse(BaseModel):
    """Deterministic offline demonstration result produced without external LLM calls."""

    trace_id: str
    trip_brief: TripBrief
    selected_destination: dict[str, Any]
    selected_transit: dict[str, Any]
    selected_lodging: dict[str, Any]
    selected_activities: list[dict[str, Any]]
    weather_advisory: dict[str, Any]
    budget_and_carbon: dict[str, Any]
    review_history: list[ReviewVerdict]
    packing_list: list[str]
    artifact_path: str
    summary_markdown: str
