"""Hotel search service with optional RapidAPI integration and realistic fallback."""

from datetime import date, timedelta
import hashlib
import logging
import math
from typing import Any
import httpx

from backend.config import get_settings
from backend.schemas import HotelOption

logger = logging.getLogger(__name__)


async def _fetch_rapidapi_hotels(
    destination: str,
    checkin_date: date,
    checkout_date: date,
    travelers: int,
    days: int,
    currency: str,
) -> list[HotelOption]:
    """Attempt live hotel lookup via RapidAPI Booking.com endpoint."""
    settings = get_settings()
    headers = {
        "x-rapidapi-key": settings.rapidapi_key,
        "x-rapidapi-host": settings.rapidapi_hotel_host,
    }
    rooms = max(1, math.ceil(travelers / 2))
    nights = max(days, 1)

    async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
        dest_resp = await client.get(
            f"https://{settings.rapidapi_hotel_host}/api/v1/hotels/searchDestination",
            headers=headers,
            params={"query": destination},
        )
        dest_resp.raise_for_status()
        dest_data: dict[str, Any] = dest_resp.json()
        places = dest_data.get("data") or []
        if not places:
            return []

        dest_id = places[0].get("dest_id")
        search_type = places[0].get("search_type", "CITY")
        if not dest_id:
            return []

        hotels_resp = await client.get(
            f"https://{settings.rapidapi_hotel_host}/api/v1/hotels/searchHotels",
            headers=headers,
            params={
                "dest_id": dest_id,
                "search_type": search_type,
                "arrival_date": checkin_date.isoformat(),
                "departure_date": checkout_date.isoformat(),
                "adults": travelers,
                "room_qty": rooms,
                "currency_code": currency,
            },
        )
        hotels_resp.raise_for_status()
        hotels_data: dict[str, Any] = hotels_resp.json()

    items = hotels_data.get("data", {}).get("hotels", [])
    options: list[HotelOption] = []
    for entry in items[:3]:
        prop = entry.get("property", {})
        name = prop.get("name", f"{destination} Stay")
        review_score = float(prop.get("reviewScore", 8.2))
        rating = round(min(max(review_score / 2.0, 3.0), 5.0), 1)
        gross_amount = float(
            prop.get("priceBreakdown", {}).get("grossPrice", {}).get("value", 0.0)
        )
        if gross_amount <= 0:
            continue
        per_night = round(gross_amount / nights, 2)
        options.append(
            HotelOption(
                name=name,
                rating=rating,
                area=prop.get("wishlistName", "Central District"),
                price_per_night=per_night,
                total_price=round(gross_amount, 2),
                currency=currency,
                amenities=["Free Wi-Fi", "Breakfast Option", "24h Front Desk"],
                source="live",
            )
        )
    return options


def _generate_realistic_hotels(
    destination: str,
    start_date: date,
    days: int,
    travelers: int,
    currency: str,
) -> list[HotelOption]:
    """Generate realistic tiered hotel options tailored to destination and dates."""
    city_title = destination.strip().title()
    seed = hashlib.sha256(f"{city_title}|{start_date.isoformat()}".encode()).digest()
    nights = max(days, 1)
    rooms = max(1, math.ceil(travelers / 2))
    fx_rate = 84.0 if currency == "INR" else 1.0

    tiers = [
        {
            "name": f"{city_title} Heritage Boutique Inn",
            "rating": 4.2,
            "area": "Old Town / Cultural Quarter",
            "base_usd_night": 55 + (seed[0] % 30),
            "amenities": ["Free Wi-Fi", "Breakfast Included", "Walking Tours"],
        },
        {
            "name": f"The {city_title} Central Residency",
            "rating": 4.5,
            "area": "City Center / Transit Hub",
            "base_usd_night": 105 + (seed[1] % 45),
            "amenities": ["Free Wi-Fi", "Fitness Center", "Airport Shuttle", "Cafe"],
        },
        {
            "name": f"{city_title} Grand Panorama Suites",
            "rating": 4.8,
            "area": "Waterfront / Scenic District",
            "base_usd_night": 185 + (seed[2] % 75),
            "amenities": ["Rooftop Pool", "Spa", "Complimentary Breakfast", "Concierge"],
        },
    ]

    options: list[HotelOption] = []
    for tier in tiers:
        per_night_raw = tier["base_usd_night"] * fx_rate * rooms
        per_night = round(per_night_raw, -2) if currency == "INR" else round(per_night_raw, 2)
        total_price = round(per_night * nights, 2)
        options.append(
            HotelOption(
                name=str(tier["name"]),
                rating=float(tier["rating"]),
                area=str(tier["area"]),
                price_per_night=float(per_night),
                total_price=total_price,
                currency=currency,
                amenities=list(tier["amenities"]),
                source="estimated",
            )
        )

    return options


async def search_hotels(
    destination: str,
    start_date: date,
    days: int,
    travelers: int,
    currency: str,
) -> list[HotelOption]:
    """Search for hotels using RapidAPI when configured, else return realistic estimates."""
    settings = get_settings()
    checkout_date = start_date + timedelta(days=max(days, 1))

    if settings.has_rapidapi_key:
        try:
            live_hotels = await _fetch_rapidapi_hotels(
                destination=destination,
                checkin_date=start_date,
                checkout_date=checkout_date,
                travelers=travelers,
                days=days,
                currency=currency,
            )
            if live_hotels:
                return live_hotels
        except Exception as exc:
            logger.warning("RapidAPI hotel lookup failed, using fallback: %s", exc)

    return _generate_realistic_hotels(
        destination=destination,
        start_date=start_date,
        days=days,
        travelers=travelers,
        currency=currency,
    )
