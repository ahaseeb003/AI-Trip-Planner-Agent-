from langgraph.graph import END, StateGraph

from graph.nodes import (
    compare_local_transport_node,
    generate_itinerary_node,
    plan_transportation_node,
    research_destination_node,
)
from graph.state import TripState


def create_trip_planner_graph():
    """Compile the LangGraph workflow for the Pakistan student trip planner."""

    workflow = StateGraph(TripState)

    workflow.add_node("plan_transportation", plan_transportation_node)
    workflow.add_node("compare_local_transport", compare_local_transport_node)
    workflow.add_node("research_destination", research_destination_node)
    workflow.add_node("generate_itinerary", generate_itinerary_node)

    workflow.set_entry_point("plan_transportation")

    workflow.add_edge("plan_transportation", "compare_local_transport")
    workflow.add_edge("compare_local_transport", "research_destination")
    workflow.add_edge("research_destination", "generate_itinerary")
    workflow.add_edge("generate_itinerary", END)

    return workflow.compile()
