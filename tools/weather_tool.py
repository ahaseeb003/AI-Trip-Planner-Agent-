from datetime import datetime
from typing import Any, Dict, List

import requests
from langchain_core.tools import tool

from config.settings import settings


def _date_diff_days(start_date: str, end_date: str) -> int:
    try:
        start = datetime.fromisoformat(start_date).date()
        end = datetime.fromisoformat(end_date).date()
        return max((end - start).days + 1, 1)
    except Exception:
        return 1


@tool
def get_weather_forecast(destination: str, start_date: str, end_date: str = "") -> Dict[str, Any]:
    """Fetch weather forecast and active alerts from WeatherAPI.com with a graceful fallback."""

    if not settings.WEATHERAPI_API_KEY:
        return {
            "destination": destination,
            "date_range": {"start": start_date, "end": end_date or start_date},
            "forecast": "Pleasant weather expected. Carry a light jacket for evenings and check local conditions before departure.",
            "alerts": [],
            "status": "Simulated (WeatherAPI key missing)",
        }

    days = min(_date_diff_days(start_date, end_date or start_date), 10)

    try:
        response = requests.get(
            f"{settings.WEATHERAPI_BASE_URL}/forecast.json",
            params={
                "key": settings.WEATHERAPI_API_KEY,
                "q": destination,
                "days": max(days, 1),
                "alerts": "yes",
                "aqi": "no",
            },
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        data = response.json()
        if response.ok:
            forecast_days: List[Dict[str, Any]] = []
            for day in data.get("forecast", {}).get("forecastday", []):
                day_info = day.get("day", {})
                forecast_days.append(
                    {
                        "date": day.get("date"),
                        "condition": day_info.get("condition", {}).get("text"),
                        "avg_temp_c": day_info.get("avgtemp_c"),
                        "max_temp_c": day_info.get("maxtemp_c"),
                        "min_temp_c": day_info.get("mintemp_c"),
                        "chance_of_rain": day_info.get("daily_chance_of_rain"),
                    }
                )

            alerts = data.get("alerts", {}).get("alert", []) or []
            summary_parts = []
            if forecast_days:
                first_day = forecast_days[0]
                summary_parts.append(
                    f"{first_day.get('condition', 'Weather data available')} around {first_day.get('avg_temp_c', 'N/A')}°C on arrival."
                )
            if alerts:
                summary_parts.append(f"{len(alerts)} active weather alert(s) found.")

            return {
                "destination": destination,
                "date_range": {"start": start_date, "end": end_date or start_date},
                "forecast": " ".join(summary_parts) or "Forecast retrieved successfully.",
                "forecast_days": forecast_days,
                "alerts": [
                    {
                        "headline": alert.get("headline"),
                        "severity": alert.get("severity"),
                        "event": alert.get("event"),
                        "effective": alert.get("effective"),
                        "expires": alert.get("expires"),
                        "desc": alert.get("desc"),
                        "instruction": alert.get("instruction"),
                    }
                    for alert in alerts
                ],
                "status": "Live WeatherAPI forecast",
            }
        return {
            "destination": destination,
            "date_range": {"start": start_date, "end": end_date or start_date},
            "forecast": "Weather forecast could not be fetched, so plan with a flexible indoor/outdoor mix.",
            "alerts": [],
            "status": f"Fallback because WeatherAPI returned: {data.get('error', {}).get('message', 'unknown error')}",
        }
    except Exception as exc:
        return {
            "destination": destination,
            "date_range": {"start": start_date, "end": end_date or start_date},
            "forecast": "Weather service unavailable right now. Carry essentials for mixed conditions.",
            "alerts": [],
            "status": f"Fallback because WeatherAPI failed: {exc}",
        }
