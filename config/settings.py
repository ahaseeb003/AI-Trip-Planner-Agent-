from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM / OpenRouter
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    MODEL_NAME: str = "deepseek/deepseek-v4-flash"
    FALLBACK_MODEL_NAME: str = "openrouter/auto"
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_RETRIES: int = 5

    # WeatherAPI.com
    WEATHERAPI_API_KEY: str = ""
    WEATHERAPI_BASE_URL: str = "https://api.weatherapi.com/v1"

    # Google Maps / Places
    GOOGLE_MAPS_API_KEY: str = ""

    # Pakistan student-travel defaults
    PETROL_PRICE_PKR: float = 299.50
    PETROL_PRICE_LAST_UPDATED: str = "2026-06-25"
    DEFAULT_BIKE_MILEAGE_KMPL: float = 40.0
    DEFAULT_RIDERS_PER_BIKE: int = 2
    CAR_COST_PER_KM_PKR: float = 32.0
    RICKSHAW_BASE_FARE_PKR: float = 120.0
    RICKSHAW_PER_KM_PKR: float = 45.0
    RICKSHAW_MAX_DISTANCE_KM: float = 25.0

    # Budget heuristics
    DEFAULT_HOSTEL_COST_PKR: int = 3500
    DEFAULT_HOTEL_COST_PKR: int = 5000
    DEFAULT_MEAL_COST_PKR: int = 700
    DEFAULT_ACTIVITY_COST_PKR: int = 1200
    DEFAULT_LOCAL_COMMUTE_PKR: int = 500
    USD_EXCHANGE_RATE: float = 280.0

    # UI / behavior
    APP_NAME: str = "AI Trip Planner Pakistan — Clean Edition"
    APP_CURRENCY: str = "PKR"
    DEFAULT_COUNTRY_CONTEXT: str = "Pakistan"
    MAX_ATTRACTIONS: int = 6
    MAX_RESTAURANTS: int = 6
    MAX_WEB_RESULTS: int = 6
    MAX_HOTELS: int = 6
    HTTP_TIMEOUT_SECONDS: int = 20


settings = Settings()
