import math
from typing import Any, Dict, List

import requests
from langchain_core.tools import tool

from config.settings import settings
from tools.local_transport_tool import find_seed_route


def _price_level_to_meal_cost(price_level: int | None) -> int:
    mapping = {
        0: 350,
        1: 700,
        2: 1400,
        3: 2600,
        4: 4500,
    }
    return mapping.get(price_level if price_level is not None else 1, settings.DEFAULT_MEAL_COST_PKR)


def _mock_restaurants(destination: str) -> List[Dict[str, Any]]:
    return [
        {
            "name": f"Student Bites {destination}",
            "rating": 4.3,
            "address": f"Main Market, {destination}",
            "price_level": 1,
            "estimated_cost_per_meal_pkr": 650,
            "photo_url": None,
            "source": "Simulated (Google Maps API key missing)",
        },
        {
            "name": f"Budget BBQ {destination}",
            "rating": 4.1,
            "address": f"Food Street, {destination}",
            "price_level": 0,
            "estimated_cost_per_meal_pkr": 350,
            "photo_url": None,
            "source": "Simulated (Google Maps API key missing)",
        },
        {
            "name": f"Campus Cafe {destination}",
            "rating": 4.0,
            "address": f"University Road, {destination}",
            "price_level": 1,
            "estimated_cost_per_meal_pkr": 700,
            "photo_url": None,
            "source": "Simulated (Google Maps API key missing)",
        },
    ]


def _mock_attractions(destination: str) -> List[Dict[str, Any]]:
    return [
        {
            "name": f"Main Attraction of {destination}",
            "rating": 4.7,
            "address": f"City Center, {destination}",
            "price_level": None,
            "estimated_cost_per_meal_pkr": None,
            "photo_url": None,
            "source": "Simulated (Google Maps API key missing)",
        },
        {
            "name": f"View Point {destination}",
            "rating": 4.6,
            "address": f"Scenic Spot, {destination}",
            "price_level": None,
            "estimated_cost_per_meal_pkr": None,
            "photo_url": None,
            "source": "Simulated (Google Maps API key missing)",
        },
    ]


@tool
def get_route_metrics(origin: str, destination: str) -> Dict[str, Any]:
    """Get route distance and driving time using Google Distance Matrix with a static fallback."""

    if not settings.GOOGLE_MAPS_API_KEY:
        seed = find_seed_route(origin, destination)
        if seed:
            return {
                "origin": origin,
                "destination": destination,
                "distance_km": float(seed.get("distance_km", 250.0)),
                "drive_duration_hours": float(seed.get("duration_hrs", 5.0)),
                "status": "Simulated (Google Maps API key missing)",
            }
        return {
            "origin": origin,
            "destination": destination,
            "distance_km": 250.0,
            "drive_duration_hours": 5.0,
            "status": "Simulated (Google Maps API key missing)",
        }

    try:
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        response = requests.get(
            url,
            params={
                "origins": origin,
                "destinations": destination,
                "mode": "driving",
                "units": "metric",
                "key": settings.GOOGLE_MAPS_API_KEY,
            },
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        data = response.json()
        element = data["rows"][0]["elements"][0]
        if response.ok and element.get("status") == "OK":
            distance_km = element["distance"]["value"] / 1000
            drive_duration_hours = element["duration"]["value"] / 3600
            return {
                "origin": origin,
                "destination": destination,
                "distance_km": round(distance_km, 1),
                "drive_duration_hours": round(drive_duration_hours, 1),
                "status": "Live Google Maps route",
            }
    except Exception:
        pass

    seed = find_seed_route(origin, destination)
    if seed:
        return {
            "origin": origin,
            "destination": destination,
            "distance_km": float(seed.get("distance_km", 250.0)),
            "drive_duration_hours": float(seed.get("duration_hrs", 5.0)),
            "status": "Fallback estimate from static route data",
        }

    return {
        "origin": origin,
        "destination": destination,
        "distance_km": 250.0,
        "drive_duration_hours": 5.0,
        "status": "Fallback estimate",
    }


@tool
def get_places_recommendations(
    destination: str,
    place_type: str,
    student_budget_only: bool = False,
    limit: int = 6,
) -> List[Dict[str, Any]]:
    """Get attractions or restaurants for a destination, with student budget filtering for restaurants."""

    max_items = max(1, min(limit, 10))

    if not settings.GOOGLE_MAPS_API_KEY:
        data = _mock_restaurants(destination) if place_type == "restaurant" else _mock_attractions(destination)
        if student_budget_only and place_type == "restaurant":
            data = [item for item in data if (item.get("price_level") or 0) <= 1]
        return data[:max_items]

    try:
        response = requests.get(
            "https://maps.googleapis.com/maps/api/place/textsearch/json",
            params={
                "query": f"{place_type} in {destination}, Pakistan",
                "key": settings.GOOGLE_MAPS_API_KEY,
            },
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        payload = response.json()
        results: List[Dict[str, Any]] = []
        for item in payload.get("results", []):
            price_level = item.get("price_level")
            if place_type == "restaurant" and student_budget_only and (price_level or 0) > 1:
                continue
            photo_url = None
            photos = item.get("photos") or []
            if photos:
                reference = photos[0].get("photo_reference")
                if reference:
                    photo_url = (
                        "https://maps.googleapis.com/maps/api/place/photo"
                        f"?maxwidth=600&photo_reference={reference}&key={settings.GOOGLE_MAPS_API_KEY}"
                    )
            results.append(
                {
                    "name": item.get("name"),
                    "rating": item.get("rating"),
                    "address": item.get("formatted_address"),
                    "place_id": item.get("place_id"),
                    "price_level": price_level,
                    "estimated_cost_per_meal_pkr": _price_level_to_meal_cost(price_level)
                    if place_type == "restaurant"
                    else None,
                    "photo_url": photo_url,
                    "source": "Google Places Text Search",
                }
            )
        if place_type == "restaurant":
            results.sort(key=lambda item: ((item.get("price_level") or 1), -(item.get("rating") or 0)))
        else:
            results.sort(key=lambda item: -(item.get("rating") or 0))
        return results[:max_items]
    except Exception as exc:
        data = _mock_restaurants(destination) if place_type == "restaurant" else _mock_attractions(destination)
        for item in data:
            item["source"] = f"Fallback mock data because Google Places failed: {exc}"
        if student_budget_only and place_type == "restaurant":
            data = [item for item in data if (item.get("price_level") or 0) <= 1]
        return data[:max_items]


@tool
def get_transport_costs(origin: str, destination: str, preference: str) -> Dict[str, Any]:
    """Return a simple comfort-transport estimate based on route metrics."""

    metrics = get_route_metrics.invoke({"origin": origin, "destination": destination})
    distance_km = float(metrics.get("distance_km", 250.0))
    drive_duration_hours = float(metrics.get("drive_duration_hours", 5.0))

    comparison = [
        {
            "mode": "Car",
            "icon": "🚗",
            "cost": round(distance_km * settings.CAR_COST_PER_KM_PKR),
            "duration": f"{drive_duration_hours:.1f}h",
            "note": metrics.get("status", "Estimated"),
        },
        {
            "mode": "Bus",
            "icon": "🚌",
            "cost": round(max(distance_km * 6.2, 450)),
            "duration": f"{max(distance_km / 52.0, 1.0):.1f}h",
            "note": "Estimated student bus fare",
        },
        {
            "mode": "Bike",
            "icon": "🏍️",
            "cost": round((distance_km / settings.DEFAULT_BIKE_MILEAGE_KMPL) * settings.PETROL_PRICE_PKR),
            "duration": f"{drive_duration_hours:.1f}h",
            "note": "Fuel-only estimate",
        },
    ]

    selected = next(
        (item for item in comparison if item["mode"].lower() == (preference or "").lower()),
        comparison[0],
    )

    return {
        "origin": origin,
        "destination": destination,
        "mode": selected["mode"],
        "estimated_cost_per_person": selected["cost"],
        "comparison": comparison,
        "distance_km": distance_km,
        "drive_duration_hours": drive_duration_hours,
    }
