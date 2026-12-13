"""Application configuration and environment variable management."""

from functools import lru_cache
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root if present
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Centralized configuration settings loaded from environment variables."""

    def __init__(self) -> None:
        self.app_name: str = "Multi-Agent Travel Planner"
        self.app_version: str = "1.0.0"

        # Google Gemini API settings
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        self.gemini_temperature: float = float(os.getenv("GEMINI_TEMPERATURE", "0.4"))

        # Optional live travel API keys
        self.amadeus_api_key: str = os.getenv("AMADEUS_API_KEY", "").strip()
        self.amadeus_api_secret: str = os.getenv("AMADEUS_API_SECRET", "").strip()
        self.rapidapi_key: str = os.getenv("RAPIDAPI_KEY", "").strip()
        self.rapidapi_flight_host: str = os.getenv(
            "RAPIDAPI_FLIGHT_HOST", "sky-scrapper.p.rapidapi.com"
        ).strip()
        self.rapidapi_hotel_host: str = os.getenv(
            "RAPIDAPI_HOTEL_HOST", "booking-com15.p.rapidapi.com"
        ).strip()

        # HTTP client defaults
        self.request_timeout: float = float(os.getenv("REQUEST_TIMEOUT", "15.0"))

    @property
    def has_gemini_key(self) -> bool:
        """Return True if a Gemini API key is configured."""
        return bool(
            self.gemini_api_key
            and not self.gemini_api_key.startswith("your_")
            and "placeholder" not in self.gemini_api_key.lower()
        )

    @property
    def has_amadeus_keys(self) -> bool:
        """Return True if both Amadeus API key and secret are configured."""
        return bool(
            self.amadeus_api_key
            and self.amadeus_api_secret
            and not self.amadeus_api_key.startswith("your_")
        )

    @property
    def has_rapidapi_key(self) -> bool:
        """Return True if a RapidAPI key is configured."""
        return bool(
            self.rapidapi_key and not self.rapidapi_key.startswith("your_")
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
