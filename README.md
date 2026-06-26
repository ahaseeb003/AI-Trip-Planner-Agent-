# Pakistan Trip Planner — Upgraded Edition 🇵🇰

A Pakistan-focused **LangGraph + Streamlit** trip planner with a cleaner interface and stronger real-world inputs.

## What changed in this upgrade

- Removed the entire **WhatsApp sharing** flow.
- Added the **required working fields**:
  - Budget
  - Departure city
  - Destination
  - Travel dates
  - Number of travelers
- Added **Interests** support:
  - Food
  - Nature
  - Museums
  - Shopping
  - Adventure
  - Nightlife
- Added a **“Can’t decide where to go”** section where the user can enter:
  - City
  - Type of place
  - Budget in PKR
  - Interests
- Added **web search powered discovery** for:
  - destination reviews
  - nearby sites / areas around the selected place
  - optional hotel suggestions by budget
- Added **researched metro / BRT fare references** for Pakistani cities.
- Added explicit **bike fuel visibility** when bike mode is selected.
- Made the interface cleaner and easier to follow.

## Main screens

1. **Trip Inputs**
2. **Can’t Decide Where to Go**
3. **Transport & Metro**
4. **Reviews, Nearby Sites & Hotels**
5. **Itinerary & Budget**

## Hotel behavior

Hotel search is now **optional**.
If the user enables it, the planner searches the web for budget-relevant hotel results and includes hotel estimates in the trip budget.
If disabled, accommodation is not added to the trip total.

## Metro / BRT references included

The app now shows fare references for:
- Lahore Metrobus
- Lahore Orange Line
- Rawalpindi / Islamabad Metrobus
- Multan Metrobus
- Peshawar BRT
- Karachi Green Line / People’s Bus

## Tech notes

### Web search dependency
This version adds DuckDuckGo-based search for reviews, nearby places, and hotel discovery.

### Existing planner flow
The planner still keeps the original LangGraph structure:
- route lookup
- local transport comparison
- destination research
- itinerary generation

## Setup

```bash
git clone https://github.com/ahaseeb003/AI-Trip-Planner-Agent-
cd Test
pip install -r requirements.txt
streamlit run app.py
```

## Required environment variables

### Core
- `OPENROUTER_API_KEY` (optional but recommended for richer itinerary generation)
- `WEATHERAPI_API_KEY`
- `GOOGLE_MAPS_API_KEY`

## Requirements summary
The upgraded app uses:
- Streamlit
- LangGraph
- LangChain
- Requests
- Pandas
- ReportLab
- DuckDuckGo Search

## License
MIT
