from typing import Any, Dict, List, Optional

import requests
from langchain_core.tools import tool

from config.settings import settings


PLACES_TEXTSEARCH_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
PLACE_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"


def _places_text_search(query: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Run a Google Places Text Search scoped to Pakistan and normalize results."""
    if not settings.GOOGLE_MAPS_API_KEY:
        return []

    params = {
        "query": query,
        "key": settings.GOOGLE_MAPS_API_KEY,
        "region": "pk",
    }

    try:
        response = requests.get(PLACES_TEXTSEARCH_URL, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
        data = response.json()
    except Exception:
        return []

    if data.get("status") not in ("OK", "ZERO_RESULTS"):
        return []

    results: List[Dict[str, Any]] = []
    for place in data.get("results", [])[:limit]:
        results.append(
            {
                "title": place.get("name", "Unnamed place"),
                "address": place.get("formatted_address", ""),
                "rating": place.get("rating"),
                "user_ratings_total": place.get("user_ratings_total"),
                "price_level": place.get("price_level"),
                "place_id": place.get("place_id"),
                "source": "Google Places",
            }
        )
    return results


def _place_details(place_id: str) -> Optional[Dict[str, Any]]:
    """Fetch reviews and extra detail for a single place."""
    if not settings.GOOGLE_MAPS_API_KEY or not place_id:
        return None

    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,rating,user_ratings_total,price_level,reviews,website",
        "key": settings.GOOGLE_MAPS_API_KEY,
    }

    try:
        response = requests.get(PLACE_DETAILS_URL, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
        data = response.json()
    except Exception:
        return None

    if data.get("status") != "OK":
        return None

    return data.get("result")


@tool
def search_destination_reviews(destination: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Get real traveler reviews and ratings for a destination using Google Places."""
    places = _places_text_search(f"tourist attractions in {destination}", limit=limit)

    reviewed: List[Dict[str, Any]] = []
    for place in places:
        details = _place_details(place.get("place_id", ""))
        snippet = ""
        if details and details.get("reviews"):
            top_review = details["reviews"][0]
            snippet = top_review.get("text", "")[:300]

        reviewed.append(
            {
                "title": place["title"],
                "address": place["address"],
                "rating": place.get("rating"),
                "review_count": place.get("user_ratings_total"),
                "snippet": snippet,
                "source": "Google Places",
            }
        )
    return reviewed[:limit]


@tool
def search_nearby_places(destination: str, limit: int = 6) -> List[Dict[str, Any]]:
    """Find real, location-verified attractions and sights near a destination."""
    return _places_text_search(f"top attractions and sights in {destination}", limit=limit)


@tool
def search_hotels_by_budget(destination: str, budget_pkr: int = 0, limit: int = 6) -> List[Dict[str, Any]]:
    """Find hotels/guest houses in a destination, filtered loosely by budget using Google Places price_level."""
    places = _places_text_search(f"budget hotels and guest houses in {destination}", limit=limit * 2)

    # price_level is 0 (free) to 4 (very expensive) — for student budgets, prefer 0-2
    max_price_level = 2 if budget_pkr and budget_pkr <= 10000 else 4

    hotels = []
    for place in places:
        price_level = place.get("price_level")
        if price_level is not None and price_level > max_price_level:
            continue
        hotels.append(place)

    return hotels[:limit]


@tool
def suggest_destinations(
    city: str,
    place_type: str,
    budget_pkr: int = 0,
    interests: List[str] | None = None,
    limit: int = 6,
) -> List[Dict[str, Any]]:
    """Suggest destination ideas using Google Places, scoped strictly to the given city."""
    interest_text = " ".join(interests or [])
    query = f"{place_type} {interest_text} in {city}".strip()

    results = _places_text_search(query, limit=limit)

    # Light relevance scoring based on interests matching the place name
    interests_lower = [i.lower() for i in (interests or [])]
    for item in results:
        score = 0
        haystack = item.get("title", "").lower()
        for interest in interests_lower:
            if interest in haystack:
                score += 1
        item["match_score"] = score

    results.sort(key=lambda item: item.get("match_score", 0), reverse=True)
    return results[:limit]