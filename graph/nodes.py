import math
from datetime import datetime
from typing import Any, Dict, List

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from config.settings import settings
from graph.state import TripState
from tools.llm_utils import LLMUnavailableError, invoke_openrouter
from tools.local_transport_tool import compare_local_transport, estimate_local_commute_pkr
from tools.maps_tool import get_places_recommendations, get_transport_costs, get_route_metrics
from tools.weather_tool import get_weather_forecast
from tools.web_insights_tool import (
    search_destination_reviews,
    search_hotels_by_budget,
    search_nearby_places,
)


def _trip_days(start_date: str, end_date: str) -> int:
    try:
        start = datetime.fromisoformat(start_date).date()
        end = datetime.fromisoformat(end_date).date()
        return max((end - start).days + 1, 1)
    except Exception:
        return 1


def _night_count(start_date: str, end_date: str) -> int:
    return max(_trip_days(start_date, end_date) - 1, 1)


def _transport_lookup(comparison: List[Dict[str, Any]], preferred: str, student_pick: str) -> Dict[str, Any]:
    preferred_lower = (preferred or "").lower().strip()
    for item in comparison:
        if item.get("mode", "").lower() == preferred_lower:
            return item
    for item in comparison:
        if item.get("mode") == student_pick:
            return item
    return comparison[0] if comparison else {
        "mode": "Bus",
        "total_cost_pkr": 0,
        "per_person_cost_pkr": 0,
        "duration_hours": 0,
    }


def _estimated_hotel_rate(state: TripState) -> int:
    if not state.get("include_hotel"):
        return 0

    hotel_budget = int(state.get("hotel_budget_pkr") or 0)
    parsed_prices = [
        int(item.get("estimated_price_pkr"))
        for item in state.get("hotel_recommendations", [])
        if item.get("estimated_price_pkr")
    ]
    if parsed_prices and hotel_budget:
        return min(min(parsed_prices), hotel_budget)
    if parsed_prices:
        return min(parsed_prices)
    if hotel_budget:
        return hotel_budget
    return settings.DEFAULT_HOSTEL_COST_PKR


def _build_fallback_itinerary(state: TripState, total_cost: float) -> tuple[list[dict[str, Any]], str]:
    days = _trip_days(state["start_date"], state["end_date"])
    attractions = state.get("attractions", []) or []
    restaurants = state.get("restaurants", []) or []
    nearby_places = state.get("nearby_places", []) or []
    weather = state.get("weather_forecast", {}).get("forecast", "Weather details unavailable.")

    itinerary_days: List[Dict[str, Any]] = []
    markdown_lines = [
        f"## {state['destination']} Student Trip Plan",
        "",
        f"**Route:** {state['starting_location']} → {state['destination']}",
        f"**Dates:** {state['start_date']} to {state['end_date']}",
        f"**Travelers:** {state['num_travelers']}",
        f"**Weather:** {weather}",
        "",
    ]

    for day in range(1, days + 1):
        attraction = attractions[(day - 1) % len(attractions)] if attractions else {"name": "Local exploration"}
        restaurant = restaurants[(day - 1) % len(restaurants)] if restaurants else {"name": "Budget-friendly local eatery"}
        nearby = nearby_places[(day - 1) % len(nearby_places)] if nearby_places else {"title": f"Scenic areas around {state['destination']}"}
        day_block = {
            "day": day,
            "title": f"Discover {attraction.get('name', state['destination'])}",
            "morning": f"Start early and head towards {attraction.get('name', 'a popular local spot')}",
            "afternoon": f"Keep costs low with sightseeing near {nearby.get('title', state['destination'])}",
            "evening": f"Wrap up with dinner at {restaurant.get('name', 'a student budget cafe')}",
        }
        itinerary_days.append(day_block)
        markdown_lines.extend(
            [
                f"### Day {day} — {day_block['title']}",
                f"- **Morning:** {day_block['morning']}",
                f"- **Afternoon:** {day_block['afternoon']}",
                f"- **Evening:** {day_block['evening']}",
                "",
            ]
        )

    markdown_lines.extend(
        [
            "## Budget Snapshot",
            f"- Estimated total: PKR {total_cost:,.0f}",
            f"- Per person: PKR {total_cost / max(state['num_travelers'], 1):,.0f}",
        ]
    )
    return itinerary_days, "\n".join(markdown_lines)


def plan_transportation_node(state: TripState) -> Dict[str, Any]:
    origin = state["starting_location"]
    destination = state["destination"]
    preference = state["transport_preference"]

    route_metrics = get_route_metrics.invoke({"origin": origin, "destination": destination})
    transport = get_transport_costs.invoke(
        {
            "origin": origin,
            "destination": destination,
            "preference": preference,
        }
    )

    return {
        "route_metrics": route_metrics,
        "transportation_options": transport.get("comparison", []),
        "messages": [AIMessage(content=f"Checked route from {origin} to {destination}.")],
        "next_node": "compare_local_transport",
        "error": "",
    }


def compare_local_transport_node(state: TripState) -> Dict[str, Any]:
    route_metrics = state.get("route_metrics", {})
    comparison = compare_local_transport.invoke(
        {
            "origin": state["starting_location"],
            "destination": state["destination"],
            "distance_km": float(route_metrics.get("distance_km", 0)),
            "drive_duration_hours": float(route_metrics.get("drive_duration_hours", 0)),
            "num_travelers": state["num_travelers"],
            "bike_mileage_kmpl": state["bike_mileage_kmpl"],
            "riders_per_bike": state["riders_per_bike"],
            "petrol_price_pkr": settings.PETROL_PRICE_PKR,
        }
    )

    return {
        "local_transport_comparison": comparison.get("comparison", []),
        "student_pick_mode": comparison.get("student_pick_mode", "Bus"),
        "messages": [
            AIMessage(
                content=(
                    f"Compared Pakistan-specific transport options. "
                    f"Cheapest viable option: {comparison.get('student_pick_mode', 'Bus')}"
                )
            )
        ],
        "next_node": "research_destination",
    }


def research_destination_node(state: TripState) -> Dict[str, Any]:
    destination = state["destination"]
    weather = get_weather_forecast.invoke(
        {
            "destination": destination,
            "start_date": state["start_date"],
            "end_date": state["end_date"],
        }
    )
    attractions = get_places_recommendations.invoke(
        {
            "destination": destination,
            "place_type": "tourist_attraction",
            "student_budget_only": False,
            "limit": settings.MAX_ATTRACTIONS,
        }
    )
    restaurants = get_places_recommendations.invoke(
        {
            "destination": destination,
            "place_type": "restaurant",
            "student_budget_only": state["student_budget_only"],
            "limit": settings.MAX_RESTAURANTS,
        }
    )
    destination_reviews = search_destination_reviews.invoke({"destination": destination, "limit": settings.MAX_WEB_RESULTS})
    nearby_places = search_nearby_places.invoke({"destination": destination, "limit": settings.MAX_WEB_RESULTS})
    hotel_recommendations = []
    if state.get("include_hotel"):
        hotel_recommendations = search_hotels_by_budget.invoke(
            {
                "destination": destination,
                "budget_pkr": int(state.get("hotel_budget_pkr") or 0),
                "limit": settings.MAX_HOTELS,
            }
        )

    return {
        "weather_forecast": weather,
        "attractions": attractions,
        "restaurants": restaurants,
        "destination_reviews": destination_reviews,
        "nearby_places": nearby_places,
        "hotel_recommendations": hotel_recommendations,
        "messages": [AIMessage(content=f"Researched {destination} weather, attractions, reviews, nearby spots, and hotels.")],
        "next_node": "generate_itinerary",
    }


def generate_itinerary_node(state: TripState) -> Dict[str, Any]:
    num_days = _trip_days(state["start_date"], state["end_date"])
    nights = _night_count(state["start_date"], state["end_date"])
    selected_transport = _transport_lookup(
        state.get("local_transport_comparison", []),
        state.get("transport_preference", ""),
        state.get("student_pick_mode", ""),
    )

    meal_candidates = [
        item.get("estimated_cost_per_meal_pkr")
        for item in state.get("restaurants", [])
        if item.get("estimated_cost_per_meal_pkr")
    ]
    meal_cost = min(meal_candidates) if meal_candidates else settings.DEFAULT_MEAL_COST_PKR

    hotel_rate = _estimated_hotel_rate(state)
    rooms_needed = math.ceil(state["num_travelers"] / 2)

    # --- Real, fixed cost: transport/petrol cannot be "adjusted down", it's what it actually costs ---
    transport_total = float(selected_transport.get("total_cost_pkr", 0))
    bike_fuel_total = transport_total if selected_transport.get("mode") == "Bike" else 0

    # --- Total entered budget is now the hard cap for the whole trip ---
    total_budget_cap = state["daily_budget_pkr"] * state["num_travelers"] * num_days
    remaining_after_transport = max(total_budget_cap - transport_total, 0)
    transport_exceeds_budget = transport_total > total_budget_cap

    # --- Reference ("real-world") estimates, used only to weight the split realistically ---
    ref_food = num_days * state["num_travelers"] * (meal_cost * 2 + 250)
    ref_activities = num_days * state["num_travelers"] * settings.DEFAULT_ACTIVITY_COST_PKR
    local_commute = estimate_local_commute_pkr(state["destination"], num_days, state["num_travelers"])
    ref_local_commute = float(local_commute.get("total_pkr", 0))
    ref_accommodation = nights * rooms_needed * hotel_rate if state.get("include_hotel") else 0

    ref_total = ref_food + ref_activities + ref_local_commute + ref_accommodation

    if ref_total <= 0:
        weights = {"food": 0.45, "activities": 0.20, "local_commute": 0.15, "accommodation": 0.20}
        food_total = remaining_after_transport * weights["food"]
        activities_total = remaining_after_transport * weights["activities"]
        local_commute_total = remaining_after_transport * weights["local_commute"]
        accommodation_total = remaining_after_transport * weights["accommodation"] if state.get("include_hotel") else 0
    else:
        scale = min(remaining_after_transport / ref_total, 1.0)
        food_total = ref_food * scale
        activities_total = ref_activities * scale
        local_commute_total = ref_local_commute * scale
        accommodation_total = ref_accommodation * scale if state.get("include_hotel") else 0

        allocated = food_total + activities_total + local_commute_total + accommodation_total
        leftover = remaining_after_transport - allocated
        if leftover > 0 and ref_total > 0:
            food_total += leftover * (ref_food / ref_total)
            activities_total += leftover * (ref_activities / ref_total)
            local_commute_total += leftover * (ref_local_commute / ref_total)
            if state.get("include_hotel"):
                accommodation_total += leftover * (ref_accommodation / ref_total)

    total_cost = accommodation_total + food_total + activities_total + local_commute_total + transport_total
    per_person = total_cost / max(state["num_travelers"], 1)

    budget_breakdown = {
        "currency": "PKR",
        "trip_days": num_days,
        "accommodation_pkr": round(accommodation_total),
        "hotel_nightly_rate_pkr": round(hotel_rate) if state.get("include_hotel") else 0,
        "food_pkr": round(food_total),
        "activities_pkr": round(activities_total),
        "local_commute_pkr": round(local_commute_total),
        "local_commute_note": local_commute.get("note", ""),
        "transport_pkr": round(transport_total),
        "bike_fuel_pkr": round(bike_fuel_total),
        "total_pkr": round(total_cost),
        "per_person_pkr": round(per_person),
        "total_budget_pkr": round(total_budget_cap),
        "selected_transport_mode": selected_transport.get("mode", state.get("student_pick_mode", "Bus")),
        "budget_fit": not transport_exceeds_budget,
        "transport_exceeds_budget": transport_exceeds_budget,
        "hotel_included": bool(state.get("include_hotel")),
    }
    prompt = f"""
You are a Pakistan-specific travel planner.
Create a realistic, budget-aware itinerary in markdown.

Trip inputs:
- Starting location: {state['starting_location']}
- Destination: {state['destination']}
- Dates: {state['start_date']} to {state['end_date']}
- Travelers: {state['num_travelers']}
- Daily budget per traveler: PKR {state['daily_budget_pkr']}
- Preferred transport: {state['transport_preference']}
- Interests: {state.get('interests', [])}
- Hotel needed: {state.get('include_hotel')}
- Hotel nightly budget: PKR {state.get('hotel_budget_pkr', 0)}

Transport comparison:
{state.get('local_transport_comparison', [])}

Weather summary:
{state.get('weather_forecast', {})}

Attractions:
{state.get('attractions', [])}

Restaurants:
{state.get('restaurants', [])}

Destination reviews:
{state.get('destination_reviews', [])}

Nearby places:
{state.get('nearby_places', [])}

Hotel suggestions:
{state.get('hotel_recommendations', [])}

Budget summary already computed:
{budget_breakdown}

Return markdown with these sections only:
1. Overview
2. Day-by-day plan
3. Nearby places worth adding
4. Student saving tips
5. Final budget summary
Keep factual values aligned with the provided budget summary and highlight one or two nearby areas from the web results.
"""

    itinerary_days: List[Dict[str, Any]] = []
    itinerary_markdown = ""
    response: AIMessage = AIMessage(content="Generated itinerary.")
    try:
        response = invoke_openrouter(
            [
                SystemMessage(content="You generate polished markdown itineraries for student travelers in Pakistan."),
                HumanMessage(content=prompt),
            ]
        )
        itinerary_markdown = str(response.content).strip()
    except LLMUnavailableError:
        response = AIMessage(content="Used deterministic itinerary fallback because the LLM was unavailable.")

    if not itinerary_markdown:
        itinerary_days, itinerary_markdown = _build_fallback_itinerary(state, total_cost)
    else:
        itinerary_days = []
        for day in range(1, num_days + 1):
            attraction = state.get("attractions", [])[(day - 1) % max(len(state.get("attractions", [])), 1)] if state.get("attractions") else {"name": state['destination']}
            itinerary_days.append(
                {
                    "day": day,
                    "title": f"Explore {attraction.get('name', state['destination'])}",
                }
            )

    trip_summary = {
        "trip_heading": f"{state['destination']} Student Trip",
        "starting_location": state["starting_location"],
        "destination": state["destination"],
        "start_date": state["start_date"],
        "end_date": state["end_date"],
        "num_travelers": state["num_travelers"],
        "transport_options": state.get("local_transport_comparison", []),
        "itinerary_days": itinerary_days,
        "total_budget_pkr": budget_breakdown["total_pkr"],
        "per_person_pkr": budget_breakdown["per_person_pkr"],
        "interests": state.get("interests", []),
        "hotel_recommendations": state.get("hotel_recommendations", []),
        "destination_reviews": state.get("destination_reviews", []),
        "nearby_places": state.get("nearby_places", []),
    }

    return {
        "budget_breakdown": budget_breakdown,
        "itinerary_days": itinerary_days,
        "itinerary_markdown": itinerary_markdown,
        "trip_summary": trip_summary,
        "messages": [response],
        "next_node": "END",
    }
