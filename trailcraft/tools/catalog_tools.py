"""Read-only search and comparison tools backed by the synthetic TrailCraft catalog."""

from __future__ import annotations

from typing import Any

from trailcraft.data.catalog import (
    ACTIVITIES,
    DESTINATIONS,
    ECO_CERTIFICATIONS,
    LODGINGS,
    SEASONAL_WEATHER,
    build_transit_routes,
    estimate_distance_km,
)
from trailcraft.tools.common import err, normalize_tags, ok

VALID_SEASONS = ("spring", "summer", "autumn", "winter")


def _resolve_destination_id(destination: str) -> str | None:
    cleaned = destination.strip().lower()
    if cleaned in DESTINATIONS:
        return cleaned
    for dest_id, meta in DESTINATIONS.items():
        if cleaned == meta["name"].lower() or cleaned in meta["name"].lower():
            return dest_id
    return None


def search_destinations(
    origin_city: str = "Portland",
    query: str = "",
    interests: list[str] | None = None,
    max_transit_hours: float = 6.0,
    step_free_only: bool = False,
    car_free_only: bool = False,
    limit: int = 3,
) -> dict[str, Any]:
    """Search and rank synthetic weekend destinations matching traveler filters.

    Args:
        origin_city: Departure city used to compute estimated distance and fastest low-carbon time.
        query: Optional destination ID, name fragment, or region keyword.
        interests: Optional list of desired tags (e.g., ["hiking", "coffee", "kayaking"]).
        max_transit_hours: Soft upper bound on one-way travel hours (1.0 to 24.0).
        step_free_only: When True, return only destinations with a step-free town core.
        car_free_only: When True, return only car-free accessible destinations.
        limit: Maximum ranked destinations returned (1 to 5).

    Returns:
        Structured envelope containing ranked `destinations` with eco-scores, fastest route preview,
        and `source_ids`.
    """
    if not origin_city.strip():
        return err(
            error_code="INVALID_ORIGIN", message="origin_city must be a non-empty city name."
        )
    bounded_limit = max(1, min(limit, len(DESTINATIONS)))
    bounded_hours = max(1.0, min(float(max_transit_hours), 24.0))
    wanted_tags = set(normalize_tags(interests))
    query_lower = query.strip().lower()

    candidates: list[dict[str, Any]] = []
    source_ids: list[str] = []

    for dest_id, dest in DESTINATIONS.items():
        if step_free_only and not dest["step_free_core"]:
            continue
        if car_free_only and not dest["car_free_friendly"]:
            continue
        if query_lower and not (
            query_lower in dest_id
            or query_lower in dest["name"].lower()
            or query_lower in dest["region"].lower()
            or query_lower in dest["tagline"].lower()
            or any(query_lower in tag for tag in dest["tags"])
        ):
            continue

        distance_km, exact = estimate_distance_km(origin_city, dest_id)
        routes = build_transit_routes(origin_city, dest_id)
        low_carbon_routes = [r for r in routes if r["is_low_carbon"]]
        best_route = min(low_carbon_routes or routes, key=lambda r: r["one_way_hours"])
        matched_tags = sorted(wanted_tags.intersection(dest["tags"]))
        within_hours = best_route["one_way_hours"] <= bounded_hours

        rank_score = (
            len(matched_tags) * 25
            + (20 if within_hours else -15)
            + dest["base_eco_score"] * 0.4
            - best_route["one_way_hours"] * 2.5
        )
        candidates.append(
            {
                "id": dest_id,
                "name": dest["name"],
                "region": dest["region"],
                "tagline": dest["tagline"],
                "tags": dest["tags"],
                "matched_tags": matched_tags,
                "base_eco_score": dest["base_eco_score"],
                "step_free_core": dest["step_free_core"],
                "car_free_friendly": dest["car_free_friendly"],
                "dietary_options": dest["dietary_options"],
                "one_way_distance_km": distance_km,
                "distance_source": "synthetic_fixture" if exact else "synthetic_distance_estimate",
                "recommended_transit_mode": best_route["mode"],
                "estimated_one_way_hours": best_route["one_way_hours"],
                "within_transit_limit": within_hours,
                "rank_score": round(rank_score, 2),
            }
        )

    if not candidates:
        return err(
            error_code="NO_DESTINATIONS_MATCH",
            message="No synthetic destinations matched all constraints. Try widening query or filters.",
            data={"available_destination_ids": sorted(DESTINATIONS.keys())},
        )

    candidates.sort(key=lambda item: (-item["rank_score"], item["estimated_one_way_hours"]))
    top = candidates[:bounded_limit]
    source_ids.extend(item["id"] for item in top)
    return ok(
        {
            "origin_city": origin_city.strip(),
            "synthetic_dataset": True,
            "total_matches": len(candidates),
            "destinations": top,
        },
        message=f"Found {len(candidates)} synthetic destination match(es); returning top {len(top)}.",
        source_ids=source_ids,
    )


def compare_transit_options(
    origin_city: str,
    destination_id: str,
    travelers: int = 2,
    prefer_low_carbon: bool = True,
    step_free_only: bool = False,
) -> dict[str, Any]:
    """Compare round-trip fares, travel durations, and kg CO2e across synthetic transit modes.

    Args:
        origin_city: Departure city name.
        destination_id: Destination slug or display name (e.g., "cedar-bay").
        travelers: Group size used to compute total group cost and emissions (1 to 8).
        prefer_low_carbon: Sort results favoring lowest emissions when True, otherwise fastest time.
        step_free_only: When True, exclude transit modes lacking step-free boarding.

    Returns:
        Structured envelope containing ranked `routes`, `flight_baseline_co2_kg_per_traveler`
        (when available), and savings vs flight.
    """
    resolved = _resolve_destination_id(destination_id)
    if not resolved:
        return err(
            error_code="UNKNOWN_DESTINATION",
            message=f"Destination '{destination_id}' was not found in the synthetic catalog.",
            data={"available_destination_ids": sorted(DESTINATIONS.keys())},
        )
    if not 1 <= travelers <= 8:
        return err(error_code="INVALID_TRAVELERS", message="travelers must be between 1 and 8.")

    routes = build_transit_routes(origin_city, resolved)
    flight = next((r for r in routes if r["mode"] == "regional_flight"), None)
    baseline_co2 = flight["round_trip_co2_kg_per_traveler"] if flight else None

    if step_free_only:
        routes = [r for r in routes if r["step_free"]]
    if not routes:
        return err(
            error_code="NO_TRANSIT_ROUTES",
            message="No transit routes matched the accessibility constraint for this corridor.",
        )

    enriched: list[dict[str, Any]] = []
    for route in routes:
        co2_pp = route["round_trip_co2_kg_per_traveler"]
        savings_pct = (
            round(((baseline_co2 - co2_pp) / baseline_co2) * 100.0, 1)
            if baseline_co2 and baseline_co2 > 0
            else 0.0
        )
        enriched.append(
            {
                **route,
                "group_round_trip_fare_usd": round(
                    route["round_trip_fare_per_traveler_usd"] * travelers, 2
                ),
                "group_round_trip_co2_kg": round(co2_pp * travelers, 1),
                "co2_savings_vs_flight_pct": max(0.0, savings_pct),
            }
        )

    if prefer_low_carbon:
        enriched.sort(
            key=lambda r: (
                not r["is_low_carbon"],
                r["round_trip_co2_kg_per_traveler"],
                r["one_way_hours"],
            )
        )
    else:
        enriched.sort(key=lambda r: (r["one_way_hours"], r["round_trip_fare_per_traveler_usd"]))

    return ok(
        {
            "origin_city": origin_city.strip(),
            "destination_id": resolved,
            "destination_name": DESTINATIONS[resolved]["name"],
            "travelers": travelers,
            "flight_baseline_co2_kg_per_traveler": baseline_co2,
            "routes": enriched,
        },
        message=f"Compared {len(enriched)} synthetic transit option(s) to {DESTINATIONS[resolved]['name']}.",
        source_ids=[resolved, *(r["id"] for r in enriched)],
    )


def search_lodging_and_activities(
    destination_id: str,
    max_nightly_usd: float = 500.0,
    interests: list[str] | None = None,
    step_free_only: bool = False,
    indoor_only: bool = False,
) -> dict[str, Any]:
    """Retrieve synthetic eco-certified lodgings and local activities for a destination.

    Args:
        destination_id: Destination slug or display name (e.g., "riverbend").
        max_nightly_usd: Optional nightly room ceiling in USD (default 500.0).
        interests: Optional traveler interest tags used to rank activities.
        step_free_only: Filter both lodgings and activities to step-free listings only.
        indoor_only: When True, return only indoor/weather-sheltered activities.

    Returns:
        Structured envelope containing `lodgings`, `activities`, `meal_cost_per_day_usd`,
        and `dietary_options`.
    """
    resolved = _resolve_destination_id(destination_id)
    if not resolved:
        return err(
            error_code="UNKNOWN_DESTINATION",
            message=f"Destination '{destination_id}' was not found in the synthetic catalog.",
            data={"available_destination_ids": sorted(DESTINATIONS.keys())},
        )
    if max_nightly_usd <= 0:
        return err(error_code="INVALID_PRICE_CAP", message="max_nightly_usd must be positive.")

    lodgings = [
        {
            **stay,
            "certification_details": ECO_CERTIFICATIONS.get(stay["certification"], {}),
        }
        for stay in LODGINGS
        if stay["destination_id"] == resolved
        and stay["nightly_rate_usd"] <= max_nightly_usd
        and (not step_free_only or stay["step_free"])
    ]
    lodgings.sort(key=lambda item: item["nightly_rate_usd"])

    wanted = set(normalize_tags(interests))
    activities: list[dict[str, Any]] = []
    for act in ACTIVITIES:
        if act["destination_id"] != resolved:
            continue
        if step_free_only and not act["step_free"]:
            continue
        if indoor_only and not act["indoor"]:
            continue
        matched = sorted(wanted.intersection(act["tags"]))
        activities.append({**act, "matched_tags": matched})
    activities.sort(key=lambda item: (-len(item["matched_tags"]), item["cost_per_person_usd"]))

    dest = DESTINATIONS[resolved]
    source_ids = [resolved, *(s["id"] for s in lodgings), *(a["id"] for a in activities)]
    return ok(
        {
            "destination_id": resolved,
            "destination_name": dest["name"],
            "meal_cost_per_day_usd": dest["meal_cost_per_day_usd"],
            "dietary_options": dest["dietary_options"],
            "lodgings": lodgings,
            "activities": activities,
        },
        message=(
            f"Found {len(lodgings)} eco-certified lodging(s) and {len(activities)} activity option(s) "
            f"in {dest['name']}."
        ),
        source_ids=source_ids,
    )


def get_weather_advisory(destination_id: str, season: str = "autumn") -> dict[str, Any]:
    """Return a synthetic seasonal weather advisory and indoor-backup guidance.

    Args:
        destination_id: Destination slug or display name (e.g., "sunmeadow").
        season: Travel season ("spring", "summer", "autumn", or "winter").

    Returns:
        Structured envelope with temperature range, rain probability, daylight hours,
        and `indoor_backup_recommended`.
    """
    resolved = _resolve_destination_id(destination_id)
    if not resolved:
        return err(
            error_code="UNKNOWN_DESTINATION",
            message=f"Destination '{destination_id}' was not found in the synthetic catalog.",
            data={"available_destination_ids": sorted(DESTINATIONS.keys())},
        )
    normalized_season = season.strip().lower()
    if normalized_season not in VALID_SEASONS:
        return err(
            error_code="INVALID_SEASON",
            message=f"season must be one of: {', '.join(VALID_SEASONS)}.",
        )

    forecast = SEASONAL_WEATHER[resolved][normalized_season]
    rain_pct = int(forecast["rain_chance_pct"])
    indoor_backup = rain_pct >= 45
    advisory = (
        "Rain likelihood is moderate to high; pair outdoor excursions with at least one indoor backup activity."
        if indoor_backup
        else "Conditions are generally favorable for outdoor plans; pack a light layer for evening cooling."
    )
    source_id = f"wx-{resolved}-{normalized_season}"
    return ok(
        {
            "destination_id": resolved,
            "destination_name": DESTINATIONS[resolved]["name"],
            "season": normalized_season,
            "synthetic_forecast": True,
            **forecast,
            "indoor_backup_recommended": indoor_backup,
            "advisory": advisory,
        },
        message=f"Loaded synthetic {normalized_season} forecast for {DESTINATIONS[resolved]['name']}.",
        source_ids=[resolved, source_id],
    )
