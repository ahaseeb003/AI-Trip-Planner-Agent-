import io
import re
import uuid
from datetime import date, timedelta
from typing import Any, Dict, List

import pandas as pd
import streamlit as st
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from config.settings import settings
from graph.graph_builder import create_trip_planner_graph
from tools.local_transport_tool import get_pakistan_transit_reference
from tools.web_insights_tool import suggest_destinations


st.set_page_config(
    page_title=settings.APP_NAME,
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)


CUSTOM_CSS = """
<style>
    .main-title {
        font-size: 2.35rem;
        font-weight: 800;
        margin-bottom: 0.15rem;
        color: #000000;
    }
    .subtitle {
        color: #475569;
        margin-bottom: 1rem;
        font-size: 1rem;
    }
    .hero-note {
        background: linear-gradient(135deg, #ecfeff 0%, #eff6ff 100%);
        border: 1px solid #bae6fd;
        border-radius: 16px;
        padding: 0.9rem 1rem;
        color: #0f172a;
        margin-bottom: 1rem;
    }
    .soft-card {
        background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
        border: 1px solid #e2e8f0;
        border-radius: 16px;
        padding: 1rem;
        box-shadow: 0 8px 20px rgba(15, 23, 42, 0.05);
        height: 100%;
    }
    .mini-note {
        background: #fff7ed;
        border: 1px solid #fdba74;
        border-radius: 12px;
        padding: 0.8rem 1rem;
        color: #9a3412;
        margin-bottom: 1rem;
    }
    .section-chip {
        display: inline-block;
        padding: 0.25rem 0.6rem;
        border-radius: 999px;
        background: #e0f2fe;
        color: #0c4a6e;
        font-size: 0.8rem;
        margin-bottom: 0.6rem;
    }
    @media (max-width: 768px) {
        .main-title { font-size: 1.75rem; }
        .block-container { padding-top: 1rem; padding-left: 1rem; padding-right: 1rem; }
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


INTEREST_OPTIONS = ["Food", "Nature", "Museums", "Shopping", "Adventure", "Nightlife"]
TRANSPORT_OPTIONS = ["Bus", "Bike", "Car", "Rickshaw", "Metro"]


def initialize_session_state() -> None:
    defaults = {
        "thread_id": str(uuid.uuid4()),
        "plan_result": None,
        "trip_inputs": {},
        "destination_suggestions": [],
        "starting_location_input": "Islamabad",
        "destination_input": "Hunza",
        "transport_input": "Bus",
        "traveler_input": 2,
        "daily_budget_input": 5000,
        "bike_mileage_input": float(settings.DEFAULT_BIKE_MILEAGE_KMPL),
        "riders_per_bike_input": int(settings.DEFAULT_RIDERS_PER_BIKE),
        "student_budget_only_input": True,
        "currency_input": "PKR",
        "interests_input": ["Nature", "Food"],
        "include_hotel_input": False,
        "hotel_budget_input": 6000,
        "idea_city_input": "Lahore",
        "idea_place_type_input": "nature",
        "idea_budget_input": 8000,
        "idea_interests_input": ["Nature", "Food"],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def safe_image(image_url: str | None, caption: str = "") -> None:
    if not image_url:
        return
    try:
        st.image(image_url, caption=caption, use_container_width=True)
    except TypeError:
        st.image(image_url, caption=caption)


def convert_amount(amount_pkr: float, currency: str) -> str:
    if currency == "USD":
        return f"USD {amount_pkr / settings.USD_EXCHANGE_RATE:,.2f}"
    return f"PKR {amount_pkr:,.0f}"


def build_pdf_bytes(result: Dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story = []

    summary = result.get("trip_summary", {})
    budget = result.get("budget_breakdown", {})

    story.append(Paragraph(summary.get("trip_heading", settings.APP_NAME), styles["Title"]))
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            (
                f"Route: {summary.get('starting_location', 'N/A')} → {summary.get('destination', 'N/A')}<br/>"
                f"Dates: {summary.get('start_date', 'N/A')} to {summary.get('end_date', 'N/A')}<br/>"
                f"Travelers: {summary.get('num_travelers', 1)}<br/>"
                f"Total budget: PKR {budget.get('total_pkr', 0):,.0f}<br/>"
                f"Per person: PKR {budget.get('per_person_pkr', 0):,.0f}"
            ),
            styles["BodyText"],
        )
    )
    story.append(Spacer(1, 12))
    story.append(Paragraph("Itinerary", styles["Heading2"]))

    markdown_text = result.get("itinerary_markdown", "No itinerary available.")
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        if line.startswith("### "):
            story.append(Paragraph(line.replace("### ", ""), styles["Heading3"]))
        elif line.startswith("## "):
            story.append(Paragraph(line.replace("## ", ""), styles["Heading2"]))
        elif line.startswith("# "):
            story.append(Paragraph(line.replace("# ", ""), styles["Heading1"]))
        else:
            bullet = "• " + line[2:] if line.startswith("- ") else line
            story.append(Paragraph(bullet, styles["BodyText"]))

    doc.build(story)
    return buffer.getvalue()


def render_place_card(place: Dict[str, Any], currency: str) -> None:
    with st.container(border=True):
        safe_image(place.get("photo_url"), place.get("name", ""))
        st.markdown(f"**{place.get('name', 'Unknown place')}**")
        rating = place.get("rating")
        if rating:
            st.caption(f"⭐ {rating} · {place.get('address', 'Address unavailable')}")
        else:
            st.caption(place.get("address", "Address unavailable"))
        if place.get("price_level") is not None:
            st.write(f"Price level: {place.get('price_level')}")
        if place.get("estimated_cost_per_meal_pkr"):
            st.write(f"Estimated meal: {convert_amount(place['estimated_cost_per_meal_pkr'], currency)}")
        st.caption(place.get("source", ""))


def render_web_result_card(item: Dict[str, Any], price_key: str | None = None) -> None:
    with st.container(border=True):
        title = item.get("title") or item.get("name") or "Web result"
        url = item.get("url") or ""
        if url:
            st.markdown(f"**[{title}]({url})**")
        else:
            st.markdown(f"**{title}**")
        if item.get("snippet"):
            st.write(item["snippet"])
        if price_key and item.get(price_key):
            st.write(f"Estimated price: PKR {int(item[price_key]):,}")
        if item.get("source"):
            st.caption(item["source"])


def render_sidebar() -> None:
    with st.sidebar:
        st.header("Planner Snapshot")
        inputs = st.session_state.get("trip_inputs", {})
        result = st.session_state.get("plan_result") or {}
        if inputs:
            st.markdown(
                f"""
**Departure city:** {inputs.get('starting_location', '—')}  
**Destination:** {inputs.get('destination', '—')}  
**Travel dates:** {inputs.get('start_date', '—')} → {inputs.get('end_date', '—')}  
**Travelers:** {inputs.get('num_travelers', '—')}  
**Budget / traveler / day:** PKR {inputs.get('daily_budget_pkr', 0):,}  
**Interests:** {', '.join(inputs.get('interests', [])) or '—'}
                """
            )
        else:
            st.info("Fill the required trip fields to generate the planner.")

        st.divider()
        st.write("**Live-feel assumptions**")
        st.caption("Metro and bus entries include researched fare references plus fallback estimates where needed.")
        st.caption("Hotels are optional and discovered from web results when enabled.")

        budget = result.get("budget_breakdown", {})
        if budget:
            st.divider()
            st.metric("Total Budget", f"PKR {budget.get('total_pkr', 0):,.0f}")
            st.metric("Per Person", f"PKR {budget.get('per_person_pkr', 0):,.0f}")
            st.metric("Transport used", budget.get("selected_transport_mode", "—"))
            st.metric("Cheapest option overall", result.get("student_pick_mode", "—"))
            if budget.get("bike_fuel_pkr"):
                st.metric("Bike Fuel", f"PKR {budget.get('bike_fuel_pkr', 0):,.0f}")


def build_initial_state(inputs: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "messages": [],
        "starting_location": inputs["starting_location"],
        "destination": inputs["destination"],
        "start_date": inputs["start_date"],
        "end_date": inputs["end_date"],
        "num_travelers": inputs["num_travelers"],
        "daily_budget_pkr": inputs["daily_budget_pkr"],
        "transport_preference": inputs["transport_preference"],
        "bike_mileage_kmpl": inputs["bike_mileage_kmpl"],
        "riders_per_bike": inputs["riders_per_bike"],
        "student_budget_only": inputs["student_budget_only"],
        "currency": inputs["currency"],
        "interests": inputs["interests"],
        "include_hotel": inputs["include_hotel"],
        "hotel_budget_pkr": inputs["hotel_budget_pkr"],
        "route_metrics": {},
        "transportation_options": [],
        "local_transport_comparison": [],
        "student_pick_mode": "",
        "weather_forecast": {},
        "attractions": [],
        "restaurants": [],
        "destination_reviews": [],
        "nearby_places": [],
        "hotel_recommendations": [],
        "budget_breakdown": {},
        "itinerary_days": [],
        "itinerary_markdown": "",
        "trip_summary": {},
        "next_node": "plan_transportation",
        "error": "",
    }


def run_trip_planner(inputs: Dict[str, Any]) -> Dict[str, Any]:
    graph = create_trip_planner_graph()
    initial_state = build_initial_state(inputs)
    config = {"configurable": {"thread_id": st.session_state.thread_id}}

    node_progress = {
        "plan_transportation": (0.25, "Checking route distance and travel time..."),
        "compare_local_transport": (0.50, "Comparing bus, bike, metro, car, and rickshaw costs..."),
        "research_destination": (0.75, "Searching attractions, reviews, nearby spots, and optional hotels..."),
        "generate_itinerary": (1.00, "Building itinerary and budget summary..."),
    }

    progress = st.progress(0)
    status_box = st.empty()
    status_box.info("Planning your trip...")
    merged_state = dict(initial_state)

    try:
        for update in graph.stream(initial_state, config=config, stream_mode="updates"):
            if not isinstance(update, dict):
                continue
            for node_name, node_data in update.items():
                if node_name in node_progress:
                    percent, label = node_progress[node_name]
                    progress.progress(percent)
                    status_box.info(label)
                if isinstance(node_data, dict):
                    merged_state.update(node_data)
        progress.progress(1.0)
        status_box.success("Trip plan ready.")
        return merged_state
    except Exception:
        status_box.warning("Progress streaming fell back to a standard run...")
        result = graph.invoke(initial_state, config=config)
        progress.progress(1.0)
        status_box.success("Trip plan ready.")
        return result


def infer_place_name(title: str) -> str:
    """Extract a usable destination/area name from a Places result title.
    Titles from food/business searches look like 'Savour Foods, Blue Area, Islamabad'.
    Using the business name itself as a trip destination breaks routing logic,
    so we drop the first comma-separated segment (the business name) and keep
    the locality/area + city instead."""
    if not title:
        return ""
    segments = [seg.strip() for seg in title.split(",") if seg.strip()]
    if len(segments) >= 2:
        return ", ".join(segments[1:])
    candidate = re.split(r"[|:\-]", title)[0].strip()
    if len(candidate) < 3:
        return title.strip()
    return candidate


initialize_session_state()
render_sidebar()

st.markdown('<div class="main-title">🧭 Pakistan Trip Planner — Upgraded Clean Interface</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="subtitle">Mandatory trip inputs are built in, WhatsApp has been removed, hotel search is optional, and the app now searches the web for destination reviews, nearby places, and idea discovery.</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="hero-note"><b>What is new:</b> required budget + departure city + destination + travel dates + travelers, interest picker, optional hotel discovery, researched metro fare references, bike fuel visibility, and a separate “can’t decide where to go” section.</div>',
    unsafe_allow_html=True,
)

trip_tab, ideas_tab, transport_tab, intel_tab, itinerary_tab = st.tabs(
    [
        "1️⃣ Trip Inputs",
        "2️⃣ Can’t Decide Where to Go",
        "3️⃣ Transport & Metro",
        "4️⃣ Reviews, Nearby Sites & Hotels",
        "5️⃣ Itinerary & Budget",
    ]
)

with trip_tab:
    st.markdown('<span class="section-chip">Required fields</span>', unsafe_allow_html=True)
    with st.form("trip_form"):
        left, right = st.columns(2)
        with left:
            if "pending_destination_input" in st.session_state:
                st.session_state["destination_input"] = st.session_state.pop("pending_destination_input")

            st.text_input("Departure city", key="starting_location_input")
            st.text_input("Destination", key="destination_input", placeholder="Hunza, Murree, Naran...")
            start_date = st.date_input("Travel start date", value=date.today() + timedelta(days=7), key="start_date_input")
            end_date = st.date_input("Travel end date", value=date.today() + timedelta(days=10), key="end_date_input")
            st.selectbox("Preferred transport", TRANSPORT_OPTIONS, key="transport_input")
        with right:
            st.number_input("Number of travelers", min_value=1, max_value=20, step=1, key="traveler_input")
            st.number_input("Budget per traveler per day (PKR)", min_value=1000, max_value=100000, step=500, key="daily_budget_input")
            st.multiselect("Interests", INTEREST_OPTIONS, key="interests_input")
            st.toggle("Show budget restaurants only", key="student_budget_only_input")
            st.radio("Display currency", ["PKR", "USD"], horizontal=True, key="currency_input")

        travel_extras_left, travel_extras_right = st.columns(2)
        with travel_extras_left:
            st.number_input(
                "Bike mileage (km/l)",
                min_value=20.0,
                max_value=80.0,
                step=1.0,
                key="bike_mileage_input",
            )
            st.number_input(
                "Riders per bike",
                min_value=1,
                max_value=3,
                step=1,
                key="riders_per_bike_input",
            )
        with travel_extras_right:
            st.toggle("Need hotel suggestions", key="include_hotel_input")
            st.number_input(
                "Hotel nightly budget (PKR)",
                min_value=0,
                max_value=50000,
                step=500,
                key="hotel_budget_input",
                disabled=not st.session_state.include_hotel_input,
            )

        submitted = st.form_submit_button("Generate trip plan", type="primary", use_container_width=True)

    if st.session_state.transport_input == "Bike":
        st.info(
            f"Bike mode enabled. Fuel estimates will use petrol at PKR {settings.PETROL_PRICE_PKR:.2f}/L and your selected bike mileage."
        )

    if submitted:
        errors = []
        if not st.session_state.starting_location_input.strip():
            errors.append("Departure city is required.")
        if not st.session_state.destination_input.strip():
            errors.append("Destination is required.")
        if end_date < start_date:
            errors.append("Travel end date must be on or after the start date.")
        if not st.session_state.interests_input:
            errors.append("Select at least one interest.")

        if errors:
            for error in errors:
                st.error(error)
        else:
            inputs = {
                "starting_location": st.session_state.starting_location_input.strip(),
                "destination": st.session_state.destination_input.strip(),
                "start_date": str(start_date),
                "end_date": str(end_date),
                "num_travelers": int(st.session_state.traveler_input),
                "daily_budget_pkr": int(st.session_state.daily_budget_input),
                "transport_preference": st.session_state.transport_input,
                "bike_mileage_kmpl": float(st.session_state.bike_mileage_input),
                "riders_per_bike": int(st.session_state.riders_per_bike_input),
                "student_budget_only": bool(st.session_state.student_budget_only_input),
                "currency": st.session_state.currency_input,
                "interests": list(st.session_state.interests_input),
                "include_hotel": bool(st.session_state.include_hotel_input),
                "hotel_budget_pkr": int(st.session_state.hotel_budget_input if st.session_state.include_hotel_input else 0),
            }
            st.session_state.trip_inputs = inputs
            st.session_state.plan_result = run_trip_planner(inputs)

    result = st.session_state.get("plan_result")
    if result:
        budget = result.get("budget_breakdown", {})
        summary_cols = st.columns(4)
        summary_cols[0].metric("Total cost", convert_amount(budget.get("total_pkr", 0), st.session_state.currency_input))
        summary_cols[1].metric("Per person", convert_amount(budget.get("per_person_pkr", 0), st.session_state.currency_input))
        summary_cols[2].metric("Transport used (your selection)", budget.get("selected_transport_mode", "—"))
        summary_cols[3].metric("Cheapest option overall", result.get("student_pick_mode", "—"))
        if (
            result.get("student_pick_mode")
            and budget.get("selected_transport_mode")
            and result.get("student_pick_mode") != budget.get("selected_transport_mode")
        ):
            st.caption(
                f"💡 Your cost is based on your selected transport ({budget.get('selected_transport_mode')}). "
                f"{result.get('student_pick_mode')} would be cheaper overall — switch 'Preferred transport' above to compare."
            )
    else:
        st.info("Generate a plan to unlock reviews, nearby places, transport comparison, and budget details.")

with ideas_tab:
    st.markdown('<span class="section-chip">Optional destination discovery</span>', unsafe_allow_html=True)
    st.write("If the user cannot decide where to go, use this section to search by city, place type, budget, and interests.")
    with st.form("ideas_form"):
        col_a, col_b = st.columns(2)
        with col_a:
            st.text_input("City", key="idea_city_input")
            st.text_input("Type of place in city", key="idea_place_type_input", placeholder="nature, family, food, shopping...")
        with col_b:
            st.number_input("Budget in PKR", min_value=1000, max_value=100000, step=500, key="idea_budget_input")
            st.multiselect("Interests for ideas", INTEREST_OPTIONS, key="idea_interests_input")
        idea_submit = st.form_submit_button("Find destination ideas", use_container_width=True)

    if idea_submit:
        if not st.session_state.idea_city_input.strip() or not st.session_state.idea_place_type_input.strip():
            st.error("City and type of place are required for destination ideas.")
        else:
            with st.spinner("Searching the web for destination ideas..."):
                st.session_state.destination_suggestions = suggest_destinations.invoke(
                    {
                        "city": st.session_state.idea_city_input.strip(),
                        "place_type": st.session_state.idea_place_type_input.strip(),
                        "budget_pkr": int(st.session_state.idea_budget_input),
                        "interests": list(st.session_state.idea_interests_input),
                        "limit": 6,
                    }
                )

    suggestions = st.session_state.get("destination_suggestions", [])
    if suggestions:
        cols = st.columns(2)
        for idx, suggestion in enumerate(suggestions):
            with cols[idx % 2]:
                render_web_result_card(suggestion)
                inferred = infer_place_name(suggestion.get("title", ""))
                if inferred and st.button(f"Use {inferred} as destination", key=f"use_suggestion_{idx}"):
                    st.session_state["pending_destination_input"] = inferred
                    st.rerun()
    else:
        st.caption("No idea search has been run yet.")

with transport_tab:
    result = st.session_state.get("plan_result")
    if not result:
        st.info("Generate a trip plan first.")
    else:
        route_metrics = result.get("route_metrics", {})
        comparison = result.get("local_transport_comparison", [])
        currency = st.session_state.trip_inputs.get("currency", "PKR")
        budget = result.get("budget_breakdown", {})

        st.markdown(
            '<div class="mini-note">Metro and BRT fares vary by city. This upgrade adds researched fare references for Lahore, Rawalpindi / Islamabad, Multan, Peshawar, and Karachi, while still keeping route estimates honest.</div>',
            unsafe_allow_html=True,
        )

        metric_cols = st.columns(4)
        metric_cols[0].metric("Distance", f"{route_metrics.get('distance_km', 0)} km")
        metric_cols[1].metric("Drive time", f"{route_metrics.get('drive_duration_hours', 0)} h")
        metric_cols[2].metric("Petrol price", f"PKR {settings.PETROL_PRICE_PKR:.2f}/L")
        metric_cols[3].metric("Bike fuel", convert_amount(budget.get("bike_fuel_pkr", 0), currency))
        st.caption(route_metrics.get("status", ""))

        rows = []
        for item in comparison:
            rows.append(
                {
                    "Mode": f"{item.get('icon', '')} {item.get('mode', '')}",
                    "Operator": item.get("operator", ""),
                    "Total": convert_amount(item.get("total_cost_pkr", 0), currency),
                    "Per person": convert_amount(item.get("per_person_cost_pkr", 0), currency),
                    "Time": f"{item.get('duration_hours', 0)} h",
                    "Viable": "Yes" if item.get("viable") else "No",
                    "Student pick": "🎓" if item.get("student_pick") else "",
                    "Notes": item.get("notes", ""),
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.subheader("Pakistani metro / BRT fare reference")
        transit_rows = []
        for item in get_pakistan_transit_reference():
            transit_rows.append(
                {
                    "City": item.get("city"),
                    "System": item.get("system"),
                    "Fare": item.get("fare_label"),
                    "Reference": item.get("source_url"),
                }
            )
        st.dataframe(pd.DataFrame(transit_rows), use_container_width=True, hide_index=True)

with intel_tab:
    result = st.session_state.get("plan_result")
    if not result:
        st.info("Generate a trip plan first.")
    else:
        weather = result.get("weather_forecast", {})
        alerts = weather.get("alerts", []) or []
        if alerts:
            for alert in alerts[:2]:
                st.warning(f"⚠️ {alert.get('headline') or alert.get('event')}: {alert.get('desc', '')}")
        elif weather.get("forecast"):
            st.caption(weather.get("forecast"))

        left, right = st.columns(2)
        with left:
            st.subheader("Web reviews of the selected place")
            review_cols = st.columns(1)
            for review in result.get("destination_reviews", [])[:6]:
                with review_cols[0]:
                    render_web_result_card(review)
        with right:
            st.subheader("Nearby sites / areas around the destination")
            nearby_cols = st.columns(1)
            for nearby in result.get("nearby_places", [])[:6]:
                with nearby_cols[0]:
                    render_web_result_card(nearby)

        st.divider()
        attraction_cols = st.columns(2)
        with attraction_cols[0]:
            st.subheader("Attractions")
            for place in result.get("attractions", [])[:4]:
                render_place_card(place, st.session_state.trip_inputs.get("currency", "PKR"))
        with attraction_cols[1]:
            st.subheader("Food picks")
            for place in result.get("restaurants", [])[:4]:
                render_place_card(place, st.session_state.trip_inputs.get("currency", "PKR"))

        st.divider()
        st.subheader("Optional hotel suggestions")
        if not st.session_state.trip_inputs.get("include_hotel"):
            st.info("Hotel search is optional and currently turned off for this plan.")
        elif result.get("hotel_recommendations"):
            hotel_cols = st.columns(2)
            for idx, hotel in enumerate(result.get("hotel_recommendations", [])[:6]):
                with hotel_cols[idx % 2]:
                    render_web_result_card(hotel, price_key="estimated_price_pkr")
        else:
            st.warning("No hotel web results were found for the current budget filter.")

with itinerary_tab:
    result = st.session_state.get("plan_result")
    if not result:
        st.info("Generate a trip plan first.")
    else:
        budget = result.get("budget_breakdown", {})
        currency = st.session_state.trip_inputs.get("currency", "PKR")
        top_cols = st.columns(4)
        top_cols[0].metric("Total trip cost", convert_amount(budget.get("total_pkr", 0), currency))
        top_cols[1].metric("Per person", convert_amount(budget.get("per_person_pkr", 0), currency))
        top_cols[2].metric("Selected transport", budget.get("selected_transport_mode", "—"))
        top_cols[3].metric("Bike fuel", convert_amount(budget.get("bike_fuel_pkr", 0), currency))

        if budget.get("hotel_included"):
            st.caption(f"Hotel included at approx. PKR {budget.get('hotel_nightly_rate_pkr', 0):,} per room per night.")
        else:
            st.caption("Hotel cost is not included in this plan.")
        if budget.get("local_commute_note"):
            st.caption(budget.get("local_commute_note"))

        st.markdown(result.get("itinerary_markdown", "No itinerary generated."))

        breakdown_rows = [
            {"Category": "Accommodation", "Amount": convert_amount(budget.get("accommodation_pkr", 0), currency)},
            {"Category": "Food", "Amount": convert_amount(budget.get("food_pkr", 0), currency)},
            {"Category": "Activities", "Amount": convert_amount(budget.get("activities_pkr", 0), currency)},
            {"Category": "Local commute", "Amount": convert_amount(budget.get("local_commute_pkr", 0), currency)},
            {"Category": "Transport", "Amount": convert_amount(budget.get("transport_pkr", 0), currency)},
            {"Category": "Bike fuel", "Amount": convert_amount(budget.get("bike_fuel_pkr", 0), currency)},
        ]
        st.dataframe(pd.DataFrame(breakdown_rows), use_container_width=True, hide_index=True)

        st.caption(f"Your total budget: PKR {budget.get('total_budget_pkr', 0):,.0f} — all categories are scaled to fit inside this.")
        if budget.get("budget_fit"):
            st.success("This plan fits inside your entered budget.")
        else:
            st.warning(f"Even {budget.get('selected_transport_mode', 'your selected transport')} alone costs more than your total budget. Increase the budget, reduce travelers, or pick a cheaper transport mode.")

        pdf_bytes = build_pdf_bytes(result)
        st.download_button(
            "Download itinerary as PDF",
            data=pdf_bytes,
            file_name="pakistan_trip_plan_upgraded.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
