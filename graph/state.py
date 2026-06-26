from typing import Annotated, Any, Dict, List, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


class TripState(TypedDict):
    """State container for the Pakistan student trip planner graph."""

    messages: Annotated[List[BaseMessage], add_messages]

    # User inputs
    starting_location: str
    destination: str
    start_date: str
    end_date: str
    num_travelers: int
    daily_budget_pkr: int
    transport_preference: str
    bike_mileage_kmpl: float
    riders_per_bike: int
    student_budget_only: bool
    currency: str
    interests: List[str]
    include_hotel: bool
    hotel_budget_pkr: int

    # Enriched planning data
    route_metrics: Dict[str, Any]
    transportation_options: List[Dict[str, Any]]
    local_transport_comparison: List[Dict[str, Any]]
    student_pick_mode: str
    weather_forecast: Dict[str, Any]
    attractions: List[Dict[str, Any]]
    restaurants: List[Dict[str, Any]]
    destination_reviews: List[Dict[str, Any]]
    nearby_places: List[Dict[str, Any]]
    hotel_recommendations: List[Dict[str, Any]]
    budget_breakdown: Dict[str, Any]
    itinerary_days: List[Dict[str, Any]]
    itinerary_markdown: str
    trip_summary: Dict[str, Any]

    # Diagnostics
    next_node: str
    error: str
