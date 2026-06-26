import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.tools import tool

from config.settings import settings


DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "local_transport_routes.json"
PAKISTAN_TRANSIT_REFERENCE: List[Dict[str, Any]] = [
    {
        "city": "Lahore",
        "aliases": ["lahore"],
        "system": "Metrobus",
        "fare_pkr": 30,
        "fare_label": "PKR 30",
        "source": "Punjab Masstransit Authority fare policy",
        "source_url": "https://pma.punjab.gov.pk/fare-policy",
    },
    {
        "city": "Lahore",
        "aliases": ["lahore", "orange line"],
        "system": "Orange Line Metro Train",
        "fare_pkr": 45,
        "fare_label": "PKR 25-45",
        "source": "Punjab Masstransit Authority fare policy",
        "source_url": "https://pma.punjab.gov.pk/fare-policy",
    },
    {
        "city": "Rawalpindi / Islamabad",
        "aliases": ["rawalpindi", "islamabad", "islamabad rawalpindi"],
        "system": "Metrobus",
        "fare_pkr": 30,
        "fare_label": "PKR 30",
        "source": "Punjab Masstransit Authority fare policy",
        "source_url": "https://pma.punjab.gov.pk/fare-policy",
    },
    {
        "city": "Multan",
        "aliases": ["multan"],
        "system": "Metrobus",
        "fare_pkr": 25,
        "fare_label": "PKR 25",
        "source": "Punjab Masstransit Authority fare policy",
        "source_url": "https://pma.punjab.gov.pk/fare-policy",
    },
    {
        "city": "Peshawar",
        "aliases": ["peshawar"],
        "system": "BRT",
        "fare_pkr": 30,
        "fare_label": "PKR 30-60",
        "source": "TransPeshawar fare page",
        "source_url": "https://transpeshawar.pk/passenger-services/fares-recharge/",
    },
    {
        "city": "Karachi",
        "aliases": ["karachi", "green line"],
        "system": "Green Line / Peoples Bus",
        "fare_pkr": 80,
        "fare_label": "PKR 80+",
        "source": "Dawn report on Karachi bus subsidy and fare change",
        "source_url": "https://www.dawn.com/news/1896926",
    },
]


def _load_catalog() -> Dict[str, Any]:
    with DATA_FILE.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalize_location(value: str) -> str:
    text = (value or "").strip().lower()
    for token in [", pakistan", " pakistan", ", punjab", ", kpk", ", sindh", ", gilgit baltistan"]:
        text = text.replace(token, "")
    return " ".join(text.split())


def _fare_range_to_avg(fare_value: str) -> Tuple[float, float, float]:
    raw = (fare_value or "0").replace(",", "")
    if "-" in raw:
        low, high = raw.split("-", 1)
        low_val = float(low)
        high_val = float(high)
        return low_val, high_val, (low_val + high_val) / 2
    amount = float(raw)
    return amount, amount, amount


def find_seed_route(origin: str, destination: str) -> Optional[Dict[str, Any]]:
    origin_norm = normalize_location(origin)
    destination_norm = normalize_location(destination)

    catalog = _load_catalog()
    for route in catalog.get("routes", []):
        route_origin = normalize_location(route.get("origin", ""))
        route_destination = normalize_location(route.get("destination", ""))
        if route_origin in origin_norm and route_destination in destination_norm:
            return route
        if route_origin == origin_norm and route_destination == destination_norm:
            return route
    for route in catalog.get("routes", []):
        route_origin = normalize_location(route.get("origin", ""))
        route_destination = normalize_location(route.get("destination", ""))
        if route_origin == destination_norm and route_destination == origin_norm:
            return route
    return None


def get_pakistan_transit_reference() -> List[Dict[str, Any]]:
    return [dict(item) for item in PAKISTAN_TRANSIT_REFERENCE]


def match_city_transit(location: str) -> Optional[Dict[str, Any]]:
    normalized = normalize_location(location)
    for item in PAKISTAN_TRANSIT_REFERENCE:
        for alias in item.get("aliases", []):
            if alias in normalized:
                return dict(item)
    return None


def should_offer_metro(origin: str, destination: str, route: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if route and route.get("category") == "metro":
        if "lahore" in normalize_location(origin) or "lahore" in normalize_location(destination):
            return next((item for item in PAKISTAN_TRANSIT_REFERENCE if item["city"] == "Lahore" and item["system"] == "Metrobus"), None)
        return next((item for item in PAKISTAN_TRANSIT_REFERENCE if item["city"] == "Rawalpindi / Islamabad"), None)

    origin_match = match_city_transit(origin)
    destination_match = match_city_transit(destination)
    if not origin_match or not destination_match:
        return None

    same_system = origin_match.get("city") == destination_match.get("city")
    twin_city_pair = {origin_match.get("city"), destination_match.get("city")} == {"Rawalpindi / Islamabad"}
    if same_system or twin_city_pair:
        return origin_match
    return None


def estimate_local_commute_pkr(destination: str, num_days: int, num_travelers: int) -> Dict[str, Any]:
    transit = match_city_transit(destination)
    days = max(int(num_days or 1), 1)
    travelers = max(int(num_travelers or 1), 1)

    if transit:
        total = transit["fare_pkr"] * 2 * days * travelers
        return {
            "total_pkr": round(total),
            "per_day_per_person_pkr": transit["fare_pkr"] * 2,
            "note": f"Estimated using {transit['system']} base fare {transit['fare_label']} in {transit['city']}.",
            "reference": transit,
        }

    total = days * travelers * settings.DEFAULT_LOCAL_COMMUTE_PKR
    return {
        "total_pkr": round(total),
        "per_day_per_person_pkr": settings.DEFAULT_LOCAL_COMMUTE_PKR,
        "note": "Fallback city commute estimate because no metro/BRT reference matched the destination.",
        "reference": None,
    }


@tool
def compare_local_transport(
    origin: str,
    destination: str,
    distance_km: float,
    drive_duration_hours: float,
    num_travelers: int,
    bike_mileage_kmpl: float = 40.0,
    riders_per_bike: int = 2,
    petrol_price_pkr: float = 0.0,
) -> Dict[str, Any]:
    """Compare Pakistan-specific student transport options using static bus data and formulas."""

    catalog = _load_catalog()
    route = find_seed_route(origin, destination)

    resolved_distance = float(distance_km or 0)
    resolved_drive_hours = float(drive_duration_hours or 0)

    if route:
        resolved_distance = resolved_distance or float(route.get("distance_km", 0))
        resolved_drive_hours = resolved_drive_hours or float(route.get("duration_hrs", 0))

    if resolved_distance <= 0:
        resolved_distance = 250.0
    if resolved_drive_hours <= 0:
        resolved_drive_hours = max(resolved_distance / 55.0, 1.0)

    travelers = max(int(num_travelers or 1), 1)
    mileage = max(float(bike_mileage_kmpl or settings.DEFAULT_BIKE_MILEAGE_KMPL), 10.0)
    riders = max(int(riders_per_bike or settings.DEFAULT_RIDERS_PER_BIKE), 1)
    petrol_price = float(petrol_price_pkr or settings.PETROL_PRICE_PKR)

    comparison: List[Dict[str, Any]] = []

    metro = should_offer_metro(origin, destination, route)
    if metro:
        comparison.append(
            {
                "mode": "Metro",
                "icon": "🚇",
                "operator": metro.get("system", "Metro / BRT"),
                "total_cost_pkr": round(metro.get("fare_pkr", 30) * travelers),
                "per_person_cost_pkr": round(metro.get("fare_pkr", 30)),
                "duration_hours": round(max(resolved_distance / 28.0, 0.3), 1),
                "viable": True,
                "student_pick": False,
                "notes": f"Live-reference fare band for {metro.get('city')}: {metro.get('fare_label')}.",
                "source": f"{metro.get('source')} · {metro.get('source_url')}",
            }
        )

    if route:
        low, high, avg = _fare_range_to_avg(str(route.get("fare_pkr", "0")))
        bus_duration = float(route.get("duration_hrs", resolved_drive_hours * 1.15))
        comparison.append(
            {
                "mode": "Bus",
                "icon": "🚌",
                "operator": route.get("operator", "Local operator"),
                "total_cost_pkr": round(avg * travelers),
                "per_person_cost_pkr": round(avg),
                "duration_hours": round(bus_duration, 1),
                "viable": True,
                "student_pick": False,
                "notes": f"Static estimated fare range PKR {int(low)}-{int(high)} from local seed data.",
                "source": f"Estimated static data · last updated {catalog.get('last_updated', 'unknown')}",
            }
        )
    else:
        estimated_bus_per_person = max(450.0, resolved_distance * 6.2)
        comparison.append(
            {
                "mode": "Bus",
                "icon": "🚌",
                "operator": "Estimated intercity bus",
                "total_cost_pkr": round(estimated_bus_per_person * travelers),
                "per_person_cost_pkr": round(estimated_bus_per_person),
                "duration_hours": round(max(resolved_distance / 52.0, 1.0), 1),
                "viable": True,
                "student_pick": False,
                "notes": "No exact operator route in static file, so distance-based estimate was used.",
                "source": f"Distance estimate · seed data last updated {catalog.get('last_updated', 'unknown')}",
            }
        )

    bikes_needed = max(math.ceil(travelers / riders), 1)
    liters_needed = resolved_distance / mileage
    bike_total = liters_needed * petrol_price * bikes_needed
    comparison.append(
        {
            "mode": "Bike",
            "icon": "🏍️",
            "operator": f"{bikes_needed} bike(s)",
            "total_cost_pkr": round(bike_total),
            "per_person_cost_pkr": round(bike_total / travelers),
            "duration_hours": round(max(resolved_drive_hours, 0.5), 1),
            "viable": resolved_distance <= 700,
            "student_pick": False,
            "notes": (
                f"Fuel only estimate using {mileage:.0f} km/l and petrol PKR {petrol_price:.2f}/L. "
                f"Riders per bike: {riders}."
            ),
            "source": f"Formula estimate · petrol price last updated {settings.PETROL_PRICE_LAST_UPDATED}",
        }
    )

    car_total = resolved_distance * settings.CAR_COST_PER_KM_PKR
    comparison.append(
        {
            "mode": "Car",
            "icon": "🚗",
            "operator": "Car / rideshare",
            "total_cost_pkr": round(car_total),
            "per_person_cost_pkr": round(car_total / travelers),
            "duration_hours": round(max(resolved_drive_hours, 0.5), 1),
            "viable": True,
            "student_pick": False,
            "notes": "Comfort option using route distance and a per-km operating estimate.",
            "source": "Google route distance when available, otherwise fallback estimate",
        }
    )

    rickshaw_viable = resolved_distance <= settings.RICKSHAW_MAX_DISTANCE_KM
    rickshaw_total = settings.RICKSHAW_BASE_FARE_PKR + (resolved_distance * settings.RICKSHAW_PER_KM_PKR)
    comparison.append(
        {
            "mode": "Rickshaw",
            "icon": "🛺",
            "operator": "Rickshaw / Qingqi",
            "total_cost_pkr": round(rickshaw_total),
            "per_person_cost_pkr": round(rickshaw_total / travelers),
            "duration_hours": round(max(resolved_distance / 20.0, 0.3), 1),
            "viable": rickshaw_viable,
            "student_pick": False,
            "notes": (
                "Base fare + per-km local estimate. "
                + ("Viable for short urban hops." if rickshaw_viable else "Too far for a realistic rickshaw trip.")
            ),
            "source": "Formula estimate for local urban transport",
        }
    )

    viable_options = [item for item in comparison if item["viable"]]
    viable_options.sort(key=lambda item: item["total_cost_pkr"])
    cheapest_mode = "None"
    if viable_options:
        cheapest_mode = viable_options[0]["mode"]
        for item in comparison:
            item["student_pick"] = item["mode"] == cheapest_mode

    return {
        "origin": origin,
        "destination": destination,
        "distance_km": round(resolved_distance, 1),
        "drive_duration_hours": round(resolved_drive_hours, 1),
        "petrol_price_pkr": petrol_price,
        "comparison": comparison,
        "student_pick_mode": cheapest_mode,
        "last_updated": catalog.get("last_updated", "unknown"),
        "notes": catalog.get("notes", ""),
        "metro_reference": metro,
    }
