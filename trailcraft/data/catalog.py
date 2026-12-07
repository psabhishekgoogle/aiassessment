"""100% synthetic destination, transit, eco-lodging, activity, and weather data.

All identifiers, prices, distances, emission factors, and weather forecasts in
this module are fictional sample fixtures safe for public repositories.
"""

from __future__ import annotations

from typing import Any

# Base emission intensity factors (kg CO2e per passenger-kilometer, round-trip scaled by 2x distance).
EMISSION_FACTORS_KG_PER_PKM: dict[str, float] = {
    "rail": 0.032,
    "electric_bus": 0.028,
    "ferry_rail": 0.045,
    "ev_carshare": 0.055,
    "regional_flight": 0.245,
}

ECO_CERTIFICATIONS: dict[str, dict[str, Any]] = {
    "GREEN-LEAF-GOLD": {
        "code": "GREEN-LEAF-GOLD",
        "tier": "Gold",
        "score_bonus": 15,
        "criteria": "100% renewable electricity, greywater recycling, zero single-use plastics.",
        "synthetic": True,
    },
    "GREEN-LEAF-SILVER": {
        "code": "GREEN-LEAF-SILVER",
        "tier": "Silver",
        "score_bonus": 9,
        "criteria": "LED/heat-pump retrofit, local sourcing above 60%, EV/bike transit access.",
        "synthetic": True,
    },
    "COMMUNITY-STEWARD": {
        "code": "COMMUNITY-STEWARD",
        "tier": "Community",
        "score_bonus": 12,
        "criteria": "Cooperative local ownership, trail conservation fund contribution (3%).",
        "synthetic": True,
    },
}

DESTINATIONS: dict[str, dict[str, Any]] = {
    "cedar-bay": {
        "id": "cedar-bay",
        "name": "Cedar Bay",
        "region": "North Coast (Synthetic)",
        "tagline": "Misty coastal boardwalks, tidal kayaking, and roastery cafes reachable by rail.",
        "tags": ["hiking", "kayaking", "coffee", "beaches", "wildlife", "photography"],
        "step_free_core": True,
        "base_eco_score": 88,
        "car_free_friendly": True,
        "distances_km": {
            "portland": 155,
            "seattle": 265,
            "denver": 1720,
            "boston": 4150,
            "san francisco": 980,
        },
        "meal_cost_per_day_usd": {"shoestring": 32, "moderate": 54, "comfort": 88},
        "dietary_options": ["vegetarian", "vegan", "gluten_free", "nut_free"],
    },
    "riverbend": {
        "id": "riverbend",
        "name": "Riverbend Village",
        "region": "Cascade Valley (Synthetic)",
        "tagline": "Riverside cycling greenway, farm-to-table market hall, and solar rail shuttle.",
        "tags": ["cycling", "local_food", "coffee", "markets", "relaxed", "hiking"],
        "step_free_core": True,
        "base_eco_score": 92,
        "car_free_friendly": True,
        "distances_km": {
            "portland": 105,
            "seattle": 295,
            "denver": 1610,
            "boston": 4020,
            "san francisco": 930,
        },
        "meal_cost_per_day_usd": {"shoestring": 28, "moderate": 46, "comfort": 78},
        "dietary_options": ["vegetarian", "vegan", "gluten_free", "dairy_free"],
    },
    "pinecrest": {
        "id": "pinecrest",
        "name": "Pinecrest Ridge",
        "region": "Timberline Highlands (Synthetic)",
        "tagline": "Alpine ridge trails, stargazing deck, and geothermal timber lodge.",
        "tags": ["hiking", "stargazing", "wellness", "photography", "snowshoeing"],
        "step_free_core": False,
        "base_eco_score": 81,
        "car_free_friendly": False,
        "distances_km": {
            "portland": 220,
            "seattle": 340,
            "denver": 140,
            "boston": 2980,
            "san francisco": 870,
        },
        "meal_cost_per_day_usd": {"shoestring": 34, "moderate": 58, "comfort": 96},
        "dietary_options": ["vegetarian", "gluten_free"],
    },
    "sunmeadow": {
        "id": "sunmeadow",
        "name": "Sunmeadow Harbor",
        "region": "Sound Archipelago (Synthetic)",
        "tagline": "Foot-ferry island cove with electric bike loop, botanical preserve, and bookstores.",
        "tags": ["kayaking", "cycling", "bookstores", "gardens", "relaxed", "coffee", "beaches"],
        "step_free_core": True,
        "base_eco_score": 94,
        "car_free_friendly": True,
        "distances_km": {
            "portland": 310,
            "seattle": 68,
            "denver": 1820,
            "boston": 4110,
            "san francisco": 1240,
        },
        "meal_cost_per_day_usd": {"shoestring": 35, "moderate": 60, "comfort": 95},
        "dietary_options": ["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"],
    },
    "oakhollow": {
        "id": "oakhollow",
        "name": "Oakhollow Arts Town",
        "region": "Maple Corridor (Synthetic)",
        "tagline": "Walkable ceramic studios, heritage tramway, cider orchards, and indie theater.",
        "tags": ["museums", "local_food", "bookstores", "coffee", "history", "cycling"],
        "step_free_core": True,
        "base_eco_score": 86,
        "car_free_friendly": True,
        "distances_km": {
            "portland": 190,
            "seattle": 380,
            "denver": 115,
            "boston": 145,
            "san francisco": 165,
        },
        "meal_cost_per_day_usd": {"shoestring": 30, "moderate": 50, "comfort": 84},
        "dietary_options": ["vegetarian", "vegan", "gluten_free", "halal"],
    },
}

LODGINGS: list[dict[str, Any]] = [
    {
        "id": "stay-cb-01",
        "destination_id": "cedar-bay",
        "name": "Driftwood Rail Hostel & Private Suites",
        "nightly_rate_usd": 118.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 0.4,
        "max_guests_per_room": 2,
        "highlights": ["Free bike lockers", "Compost breakfast bar", "Walkable to boardwalk"],
    },
    {
        "id": "stay-cb-02",
        "destination_id": "cedar-bay",
        "name": "Lantern Cove Eco-Boutique Hotel",
        "nightly_rate_usd": 215.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 0.8,
        "max_guests_per_room": 2,
        "highlights": ["Solar hot water", "Harbor deck", "EV charging"],
    },
    {
        "id": "stay-rb-01",
        "destination_id": "riverbend",
        "name": "Alder Creek Coop Inn",
        "nightly_rate_usd": 98.0,
        "certification": "COMMUNITY-STEWARD",
        "step_free": True,
        "distance_from_station_km": 0.3,
        "max_guests_per_room": 2,
        "highlights": ["Orchard courtyard", "Zero-waste refill station", "Next to bike path"],
    },
    {
        "id": "stay-rb-02",
        "destination_id": "riverbend",
        "name": "Millhouse Passive-Solar Lodge",
        "nightly_rate_usd": 175.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 0.6,
        "max_guests_per_room": 4,
        "highlights": ["Geothermal suites", "Local bakery vouchers", "Quiet river rooms"],
    },
    {
        "id": "stay-pc-01",
        "destination_id": "pinecrest",
        "name": "Switchback Bunkhouse & Cabins",
        "nightly_rate_usd": 110.0,
        "certification": "COMMUNITY-STEWARD",
        "step_free": False,
        "distance_from_station_km": 2.4,
        "max_guests_per_room": 4,
        "highlights": ["Trailhead access", "Shuttle pick-up", "Gear drying room"],
    },
    {
        "id": "stay-pc-02",
        "destination_id": "pinecrest",
        "name": "Starlight Geothermal Retreat",
        "nightly_rate_usd": 230.0,
        "certification": "GREEN-LEAF-SILVER",
        "step_free": True,
        "distance_from_station_km": 1.8,
        "max_guests_per_room": 2,
        "highlights": ["Observatory terrace", "Heated soaking pool", "Step-free ground suites"],
    },
    {
        "id": "stay-sm-01",
        "destination_id": "sunmeadow",
        "name": "Harbor Bell Solar Guesthouse",
        "nightly_rate_usd": 135.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 0.2,
        "max_guests_per_room": 2,
        "highlights": ["200m from ferry dock", "Included commuter bikes", "Rainwater garden"],
    },
    {
        "id": "stay-sm-02",
        "destination_id": "sunmeadow",
        "name": "Fernpoint Pavilion Suites",
        "nightly_rate_usd": 245.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 1.1,
        "max_guests_per_room": 2,
        "highlights": ["Cove sunrise terrace", "Electric shuttle", "Plant-forward bistro"],
    },
    {
        "id": "stay-oh-01",
        "destination_id": "oakhollow",
        "name": "Kiln & Clover Townhouse",
        "nightly_rate_usd": 108.0,
        "certification": "GREEN-LEAF-SILVER",
        "step_free": True,
        "distance_from_station_km": 0.3,
        "max_guests_per_room": 2,
        "highlights": ["Tram stop outside", "Artisan tea lounge", "Refillable amenities"],
    },
    {
        "id": "stay-oh-02",
        "destination_id": "oakhollow",
        "name": "Stationmaster Heritage Eco-Inn",
        "nightly_rate_usd": 182.0,
        "certification": "GREEN-LEAF-GOLD",
        "step_free": True,
        "distance_from_station_km": 0.1,
        "max_guests_per_room": 4,
        "highlights": ["Restored depot loft", "Heat-pump HVAC", "Courtyard bike rack"],
    },
]

ACTIVITIES: list[dict[str, Any]] = [
    # Cedar Bay
    {
        "id": "act-cb-01",
        "destination_id": "cedar-bay",
        "name": "Spruce Headland Loop Hike",
        "tags": ["hiking", "photography", "wildlife"],
        "cost_per_person_usd": 0.0,
        "duration_hours": 2.5,
        "indoor": False,
        "step_free": False,
        "co2_kg_per_person": 0.0,
    },
    {
        "id": "act-cb-02",
        "destination_id": "cedar-bay",
        "name": "Guided Estuary Morning Kayak",
        "tags": ["kayaking", "wildlife"],
        "cost_per_person_usd": 42.0,
        "duration_hours": 2.0,
        "indoor": False,
        "step_free": False,
        "co2_kg_per_person": 0.2,
    },
    {
        "id": "act-cb-03",
        "destination_id": "cedar-bay",
        "name": "Harbor Micro-Roastery Cupping Flight",
        "tags": ["coffee", "local_food"],
        "cost_per_person_usd": 18.0,
        "duration_hours": 1.5,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.3,
    },
    {
        "id": "act-cb-04",
        "destination_id": "cedar-bay",
        "name": "Accessible Cedar Marsh Boardwalk & Marine Center",
        "tags": ["hiking", "wildlife", "beaches", "museums"],
        "cost_per_person_usd": 10.0,
        "duration_hours": 2.0,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    # Riverbend Village
    {
        "id": "act-rb-01",
        "destination_id": "riverbend",
        "name": "Greenway E-Bike River Trail",
        "tags": ["cycling", "relaxed", "photography"],
        "cost_per_person_usd": 24.0,
        "duration_hours": 2.5,
        "indoor": False,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    {
        "id": "act-rb-02",
        "destination_id": "riverbend",
        "name": "Saturday Producers Market & Tasting Pass",
        "tags": ["local_food", "markets", "coffee"],
        "cost_per_person_usd": 20.0,
        "duration_hours": 2.0,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.2,
    },
    {
        "id": "act-rb-03",
        "destination_id": "riverbend",
        "name": "Meadow Bluff Conservation Walk",
        "tags": ["hiking", "wildlife"],
        "cost_per_person_usd": 0.0,
        "duration_hours": 2.0,
        "indoor": False,
        "step_free": False,
        "co2_kg_per_person": 0.0,
    },
    {
        "id": "act-rb-04",
        "destination_id": "riverbend",
        "name": "Small-Batch Sourdough & Espresso Workshop",
        "tags": ["local_food", "coffee"],
        "cost_per_person_usd": 32.0,
        "duration_hours": 2.0,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.4,
    },
    # Pinecrest Ridge
    {
        "id": "act-pc-01",
        "destination_id": "pinecrest",
        "name": "Granite Saddle Ridge Hike",
        "tags": ["hiking", "photography"],
        "cost_per_person_usd": 0.0,
        "duration_hours": 3.5,
        "indoor": False,
        "step_free": False,
        "co2_kg_per_person": 0.0,
    },
    {
        "id": "act-pc-02",
        "destination_id": "pinecrest",
        "name": "Dark-Sky Ranger Stargazing Session",
        "tags": ["stargazing", "photography", "relaxed"],
        "cost_per_person_usd": 15.0,
        "duration_hours": 1.5,
        "indoor": False,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    {
        "id": "act-pc-03",
        "destination_id": "pinecrest",
        "name": "Mineral Spring Sauna Pass",
        "tags": ["wellness", "relaxed"],
        "cost_per_person_usd": 38.0,
        "duration_hours": 2.0,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.5,
    },
    # Sunmeadow Harbor
    {
        "id": "act-sm-01",
        "destination_id": "sunmeadow",
        "name": "Cove Lighthouse Kayak Paddle",
        "tags": ["kayaking", "beaches"],
        "cost_per_person_usd": 45.0,
        "duration_hours": 2.0,
        "indoor": False,
        "step_free": False,
        "co2_kg_per_person": 0.2,
    },
    {
        "id": "act-sm-02",
        "destination_id": "sunmeadow",
        "name": "Native Conservatory & Quiet Gardens",
        "tags": ["gardens", "relaxed", "photography"],
        "cost_per_person_usd": 14.0,
        "duration_hours": 1.5,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    {
        "id": "act-sm-03",
        "destination_id": "sunmeadow",
        "name": "Island Perimeter Cycle & Roastery Stop",
        "tags": ["cycling", "coffee", "bookstores"],
        "cost_per_person_usd": 16.0,
        "duration_hours": 2.5,
        "indoor": False,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    {
        "id": "act-sm-04",
        "destination_id": "sunmeadow",
        "name": "Tidepool Bookshop Reading Hour & Tea",
        "tags": ["bookstores", "coffee", "relaxed"],
        "cost_per_person_usd": 12.0,
        "duration_hours": 1.5,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    # Oakhollow Arts Town
    {
        "id": "act-oh-01",
        "destination_id": "oakhollow",
        "name": "Ceramic Collective Studio Walk & Gallery",
        "tags": ["museums", "history", "bookstores"],
        "cost_per_person_usd": 12.0,
        "duration_hours": 2.0,
        "indoor": True,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
    {
        "id": "act-oh-02",
        "destination_id": "oakhollow",
        "name": "Heritage Tram & Cider Orchard Loop",
        "tags": ["local_food", "history", "relaxed"],
        "cost_per_person_usd": 22.0,
        "duration_hours": 2.5,
        "indoor": False,
        "step_free": True,
        "co2_kg_per_person": 0.3,
    },
    {
        "id": "act-oh-03",
        "destination_id": "oakhollow",
        "name": "Canal Towpath Bike Ride & Espresso",
        "tags": ["cycling", "coffee"],
        "cost_per_person_usd": 18.0,
        "duration_hours": 2.0,
        "indoor": False,
        "step_free": True,
        "co2_kg_per_person": 0.1,
    },
]

SEASONAL_WEATHER: dict[str, dict[str, dict[str, Any]]] = {
    "cedar-bay": {
        "spring": {
            "temp_c_range": [9, 16],
            "rain_chance_pct": 55,
            "condition": "passing coastal showers",
            "daylight_hours": 13.0,
        },
        "summer": {
            "temp_c_range": [14, 22],
            "rain_chance_pct": 18,
            "condition": "bright breezy afternoon",
            "daylight_hours": 15.2,
        },
        "autumn": {
            "temp_c_range": [10, 17],
            "rain_chance_pct": 45,
            "condition": "crisp mist with sunny breaks",
            "daylight_hours": 10.8,
        },
        "winter": {
            "temp_c_range": [5, 11],
            "rain_chance_pct": 75,
            "condition": "steady rain and ocean swell",
            "daylight_hours": 8.8,
        },
    },
    "riverbend": {
        "spring": {
            "temp_c_range": [10, 19],
            "rain_chance_pct": 35,
            "condition": "mild valley blooms",
            "daylight_hours": 13.1,
        },
        "summer": {
            "temp_c_range": [16, 28],
            "rain_chance_pct": 10,
            "condition": "warm sunny skies",
            "daylight_hours": 15.1,
        },
        "autumn": {
            "temp_c_range": [9, 18],
            "rain_chance_pct": 25,
            "condition": "golden foliage and clear air",
            "daylight_hours": 10.9,
        },
        "winter": {
            "temp_c_range": [2, 9],
            "rain_chance_pct": 60,
            "condition": "cool overcast drizzle",
            "daylight_hours": 8.9,
        },
    },
    "pinecrest": {
        "spring": {
            "temp_c_range": [3, 13],
            "rain_chance_pct": 40,
            "condition": "muddy lower trails, crisp sun",
            "daylight_hours": 12.9,
        },
        "summer": {
            "temp_c_range": [10, 23],
            "rain_chance_pct": 20,
            "condition": "clear alpine mornings",
            "daylight_hours": 14.8,
        },
        "autumn": {
            "temp_c_range": [2, 14],
            "rain_chance_pct": 30,
            "condition": "brisk ridges and clear stars",
            "daylight_hours": 11.0,
        },
        "winter": {
            "temp_c_range": [-7, 2],
            "rain_chance_pct": 65,
            "condition": "snowpack and icy roads",
            "daylight_hours": 9.1,
        },
    },
    "sunmeadow": {
        "spring": {
            "temp_c_range": [9, 16],
            "rain_chance_pct": 40,
            "condition": "mild marine haze",
            "daylight_hours": 13.2,
        },
        "summer": {
            "temp_c_range": [14, 24],
            "rain_chance_pct": 12,
            "condition": "calm water and warm sun",
            "daylight_hours": 15.6,
        },
        "autumn": {
            "temp_c_range": [9, 16],
            "rain_chance_pct": 48,
            "condition": "cool breeze with light showers",
            "daylight_hours": 10.6,
        },
        "winter": {
            "temp_c_range": [4, 10],
            "rain_chance_pct": 70,
            "condition": "blustery showers",
            "daylight_hours": 8.5,
        },
    },
    "oakhollow": {
        "spring": {
            "temp_c_range": [9, 18],
            "rain_chance_pct": 38,
            "condition": "fresh air and light drizzle",
            "daylight_hours": 13.0,
        },
        "summer": {
            "temp_c_range": [16, 27],
            "rain_chance_pct": 22,
            "condition": "warm sunny evenings",
            "daylight_hours": 14.9,
        },
        "autumn": {
            "temp_c_range": [8, 17],
            "rain_chance_pct": 28,
            "condition": "crisp orchard sunshine",
            "daylight_hours": 10.9,
        },
        "winter": {
            "temp_c_range": [0, 7],
            "rain_chance_pct": 50,
            "condition": "chilly skies, occasional sleet",
            "daylight_hours": 9.0,
        },
    },
}


def estimate_distance_km(origin_city: str, destination_id: str) -> tuple[int, bool]:
    """Return (one_way_km, is_exact_fixture) using deterministic synthetic lookup."""
    dest = DESTINATIONS[destination_id]
    normalized = origin_city.strip().lower()
    if normalized in dest["distances_km"]:
        return int(dest["distances_km"][normalized]), True
    # Deterministic synthetic fallback between 160 km and 540 km for unrecognized cities
    seed = sum(ord(ch) for ch in f"{normalized}:{destination_id}")
    return 160 + (seed % 380), False


def build_transit_routes(origin_city: str, destination_id: str) -> list[dict[str, Any]]:
    """Generate deterministic round-trip synthetic transit choices for a corridor."""
    distance_km, exact = estimate_distance_km(origin_city, destination_id)
    round_trip_km = distance_km * 2
    routes: list[dict[str, Any]] = []

    if destination_id == "sunmeadow":
        routes.append(
            _make_route(
                destination_id=destination_id,
                mode="ferry_rail",
                label="Regional Rail + Electric Foot Ferry",
                distance_km=distance_km,
                one_way_hours=round(distance_km / 62.0 + 0.5, 1),
                round_trip_fare_usd=round(24.0 + distance_km * 0.17, 2),
                co2_kg_per_traveler=round(
                    round_trip_km * EMISSION_FACTORS_KG_PER_PKM["ferry_rail"], 1
                ),
                step_free=True,
                frequency="Every 2 hours",
                exact_fixture=exact,
            )
        )

    if distance_km <= 1200:
        routes.append(
            _make_route(
                destination_id=destination_id,
                mode="rail",
                label="GreenLine Regional Rail",
                distance_km=distance_km,
                one_way_hours=round(distance_km / 88.0 + 0.25, 1),
                round_trip_fare_usd=round(22.0 + distance_km * 0.19, 2),
                co2_kg_per_traveler=round(round_trip_km * EMISSION_FACTORS_KG_PER_PKM["rail"], 1),
                step_free=True,
                frequency="Every 2-3 hours",
                exact_fixture=exact,
            )
        )
        routes.append(
            _make_route(
                destination_id=destination_id,
                mode="electric_bus",
                label="VoltCoach Express Bus",
                distance_km=distance_km,
                one_way_hours=round(distance_km / 72.0 + 0.35, 1),
                round_trip_fare_usd=round(14.0 + distance_km * 0.12, 2),
                co2_kg_per_traveler=round(
                    round_trip_km * EMISSION_FACTORS_KG_PER_PKM["electric_bus"], 1
                ),
                step_free=True,
                frequency="4 departures daily",
                exact_fixture=exact,
            )
        )

    if distance_km <= 900:
        routes.append(
            _make_route(
                destination_id=destination_id,
                mode="ev_carshare",
                label="Shared Electric Hatchback",
                distance_km=distance_km,
                one_way_hours=round(distance_km / 82.0 + 0.2, 1),
                round_trip_fare_usd=round(48.0 + distance_km * 0.22, 2),
                co2_kg_per_traveler=round(
                    round_trip_km * EMISSION_FACTORS_KG_PER_PKM["ev_carshare"], 1
                ),
                step_free=False,
                frequency="On-demand pickup",
                exact_fixture=exact,
            )
        )

    if distance_km >= 240:
        routes.append(
            _make_route(
                destination_id=destination_id,
                mode="regional_flight",
                label="Short-Haul Regional Flight + Airport Shuttle",
                distance_km=distance_km,
                one_way_hours=round(distance_km / 640.0 + 2.1, 1),
                round_trip_fare_usd=round(145.0 + distance_km * 0.16, 2),
                co2_kg_per_traveler=round(
                    round_trip_km * EMISSION_FACTORS_KG_PER_PKM["regional_flight"], 1
                ),
                step_free=True,
                frequency="2 departures daily",
                exact_fixture=exact,
            )
        )

    return routes


def _make_route(
    *,
    destination_id: str,
    mode: str,
    label: str,
    distance_km: int,
    one_way_hours: float,
    round_trip_fare_usd: float,
    co2_kg_per_traveler: float,
    step_free: bool,
    frequency: str,
    exact_fixture: bool,
) -> dict[str, Any]:
    return {
        "id": f"route-{destination_id}-{mode}",
        "destination_id": destination_id,
        "mode": mode,
        "label": label,
        "one_way_distance_km": distance_km,
        "one_way_hours": one_way_hours,
        "round_trip_fare_per_traveler_usd": round_trip_fare_usd,
        "round_trip_co2_kg_per_traveler": co2_kg_per_traveler,
        "is_low_carbon": mode != "regional_flight",
        "step_free": step_free,
        "frequency": frequency,
        "distance_source": "synthetic_fixture" if exact_fixture else "synthetic_distance_estimate",
    }
