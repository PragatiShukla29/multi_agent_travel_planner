"""Flight search service with live Amadeus/RapidAPI hooks and realistic fallback."""

from datetime import date, timedelta
import hashlib
import logging
from typing import Any
import httpx

from backend.config import get_settings
from backend.schemas import FlightOption

logger = logging.getLogger(__name__)

# Common city-to-IATA lookup for quick resolution in live and estimated modes
CITY_IATA_MAP: dict[str, str] = {
    "delhi": "DEL",
    "new delhi": "DEL",
    "mumbai": "BOM",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "chennai": "MAA",
    "hyderabad": "HYD",
    "kolkata": "CCU",
    "goa": "GOI",
    "jaipur": "JAI",
    "kochi": "COK",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "london": "LON",
    "paris": "PAR",
    "new york": "NYC",
    "san francisco": "SFO",
    "los angeles": "LAX",
    "chicago": "ORD",
    "tokyo": "TYO",
    "singapore": "SIN",
    "dubai": "DXB",
    "bangkok": "BKK",
    "bali": "DPS",
    "denpasar": "DPS",
    "rome": "ROM",
    "barcelona": "BCN",
    "amsterdam": "AMS",
    "sydney": "SYD",
    "toronto": "YYZ",
    "istanbul": "IST",
    "seoul": "ICN",
}

INDIAN_HUBS = {"DEL", "BOM", "BLR", "MAA", "HYD", "CCU", "GOI", "JAI", "COK", "PNQ", "AMD"}
US_HUBS = {"NYC", "SFO", "LAX", "ORD"}


def _guess_iata(city: str) -> str:
    """Resolve a city name to a 3-letter IATA code or reasonable uppercase prefix."""
    normalized = city.strip().lower()
    if normalized in CITY_IATA_MAP:
        return CITY_IATA_MAP[normalized]
    letters = "".join(ch for ch in normalized if ch.isalpha()).upper()
    return (letters[:3] or "XXX").ljust(3, "X")


def _select_airlines(origin_code: str, dest_code: str) -> list[tuple[str, str]]:
    """Choose region-appropriate airlines and carrier prefixes."""
    if origin_code in INDIAN_HUBS and dest_code in INDIAN_HUBS:
        return [("IndiGo", "6E"), ("Air India", "AI"), ("Akasa Air", "QP")]
    if origin_code in US_HUBS and dest_code in US_HUBS:
        return [("Delta Air Lines", "DL"), ("United Airlines", "UA"), ("JetBlue", "B6")]
    return [("Emirates", "EK"), ("Singapore Airlines", "SQ"), ("Lufthansa", "LH")]


async def _fetch_amadeus_flights(
    origin_code: str,
    dest_code: str,
    departure_date: date,
    return_date: date,
    travelers: int,
    currency: str,
) -> list[FlightOption]:
    """Attempt live round-trip search via Amadeus Self-Service API."""
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
        token_resp = await client.post(
            "https://test.api.amadeus.com/v1/security/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": settings.amadeus_api_key,
                "client_secret": settings.amadeus_api_secret,
            },
        )
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]

        offers_resp = await client.get(
            "https://test.api.amadeus.com/v2/shopping/flight-offers",
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "originLocationCode": origin_code,
                "destinationLocationCode": dest_code,
                "departureDate": departure_date.isoformat(),
                "returnDate": return_date.isoformat(),
                "adults": travelers,
                "currencyCode": currency,
                "max": 3,
            },
        )
        offers_resp.raise_for_status()
        payload: dict[str, Any] = offers_resp.json()

    carriers = payload.get("dictionaries", {}).get("carriers", {})
    options: list[FlightOption] = []
    for offer in payload.get("data", [])[:3]:
        itineraries = offer.get("itineraries") or []
        if not itineraries:
            continue
        outbound = itineraries[0]
        segments = outbound.get("segments") or []
        if not segments:
            continue
        first_seg = segments[0]
        last_seg = segments[-1]
        carrier_code = first_seg.get("carrierCode", "XX")
        airline_name = carriers.get(carrier_code, carrier_code)
        flight_num = f"{carrier_code}-{first_seg.get('number', '101')}"
        duration_raw = str(outbound.get("duration", "PT3H00M")).replace("PT", "").lower()
        total_price = float(offer.get("price", {}).get("total", 0.0))

        options.append(
            FlightOption(
                airline=airline_name,
                flight_number=flight_num,
                origin=origin_code,
                destination=dest_code,
                departure_time=first_seg.get("departure", {}).get("at", "")[-8:-3] or "08:30",
                arrival_time=last_seg.get("arrival", {}).get("at", "")[-8:-3] or "11:45",
                duration=duration_raw,
                stops=max(len(segments) - 1, 0),
                price=round(total_price, 2),
                currency=currency,
                source="live",
            )
        )
    return options


async def _fetch_rapidapi_flights(
    origin_code: str,
    dest_code: str,
    departure_date: date,
    currency: str,
) -> list[FlightOption]:
    """Attempt live flight search via RapidAPI if configured."""
    settings = get_settings()
    headers = {
        "x-rapidapi-key": settings.rapidapi_key,
        "x-rapidapi-host": settings.rapidapi_flight_host,
    }
    async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
        resp = await client.get(
            f"https://{settings.rapidapi_flight_host}/api/v1/flights/searchFlights",
            headers=headers,
            params={
                "originSkyId": origin_code,
                "destinationSkyId": dest_code,
                "date": departure_date.isoformat(),
                "currency": currency,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    itineraries = data.get("data", {}).get("itineraries", [])
    options: list[FlightOption] = []
    for item in itineraries[:3]:
        legs = item.get("legs") or []
        if not legs:
            continue
        leg = legs[0]
        carriers = leg.get("carriers", {}).get("marketing", [])
        airline_name = carriers[0].get("name", "Partner Air") if carriers else "Partner Air"
        duration_mins = int(leg.get("durationInMinutes", 180))
        hours, mins = divmod(duration_mins, 60)
        price_raw = float(item.get("price", {}).get("raw", 0.0))
        if price_raw <= 0:
            continue
        options.append(
            FlightOption(
                airline=airline_name,
                flight_number=f"{origin_code}-{dest_code}",
                origin=origin_code,
                destination=dest_code,
                departure_time=str(leg.get("departure", ""))[11:16] or "09:15",
                arrival_time=str(leg.get("arrival", ""))[11:16] or "12:30",
                duration=f"{hours}h {mins:02d}m",
                stops=int(leg.get("stopCount", 0)),
                price=round(price_raw, 2),
                currency=currency,
                source="live",
            )
        )
    return options


def _generate_realistic_flights(
    origin: str,
    destination: str,
    start_date: date,
    travelers: int,
    currency: str,
) -> list[FlightOption]:
    """Generate deterministic, route-aware round-trip flight estimates."""
    origin_code = _guess_iata(origin)
    dest_code = _guess_iata(destination)
    airlines = _select_airlines(origin_code, dest_code)

    seed_bytes = hashlib.sha256(
        f"{origin.lower()}|{destination.lower()}|{start_date.isoformat()}".encode()
    ).digest()

    is_domestic_in = origin_code in INDIAN_HUBS and dest_code in INDIAN_HUBS
    is_domestic_us = origin_code in US_HUBS and dest_code in US_HUBS

    # Base round-trip fare per traveler in USD
    if is_domestic_in:
        base_usd = 110 + (seed_bytes[0] % 65)
        base_minutes = 110 + (seed_bytes[1] % 95)
    elif is_domestic_us:
        base_usd = 240 + (seed_bytes[0] % 160)
        base_minutes = 165 + (seed_bytes[1] % 190)
    else:
        base_usd = 520 + (seed_bytes[0] % 420)
        base_minutes = 340 + (seed_bytes[1] % 360)

    fx_rate = 84.0 if currency == "INR" else 1.0
    departure_hours = [6, 11, 18]
    price_multipliers = [1.0, 1.14, 0.88]
    stop_counts = [0, 0, 1]

    options: list[FlightOption] = []
    for idx, (airline_name, prefix) in enumerate(airlines):
        dep_hour = (departure_hours[idx] + (seed_bytes[idx + 2] % 3)) % 24
        dep_min = (seed_bytes[idx + 5] % 4) * 15
        flight_mins = base_minutes + (idx * 35 if stop_counts[idx] else idx * 10)

        total_dep_mins = dep_hour * 60 + dep_min
        arr_total_mins = (total_dep_mins + flight_mins) % (24 * 60)
        arr_hour, arr_min = divmod(arr_total_mins, 60)
        dur_h, dur_m = divmod(flight_mins, 60)

        flight_num = f"{prefix}-{100 + ((seed_bytes[idx + 8] * 7) % 850)}"
        total_price = base_usd * price_multipliers[idx] * travelers * fx_rate
        rounded_price = round(total_price, -2) if currency == "INR" else round(total_price, 2)

        options.append(
            FlightOption(
                airline=airline_name,
                flight_number=flight_num,
                origin=origin_code,
                destination=dest_code,
                departure_time=f"{dep_hour:02d}:{dep_min:02d}",
                arrival_time=f"{arr_hour:02d}:{arr_min:02d}",
                duration=f"{dur_h}h {dur_m:02d}m",
                stops=stop_counts[idx],
                price=float(rounded_price),
                currency=currency,
                source="estimated",
            )
        )

    return sorted(options, key=lambda item: item.price)


async def search_flights(
    origin: str,
    destination: str,
    start_date: date,
    days: int,
    travelers: int,
    currency: str,
) -> list[FlightOption]:
    """Search for round-trip flights using live APIs when configured, else fallback."""
    settings = get_settings()
    origin_code = _guess_iata(origin)
    dest_code = _guess_iata(destination)
    return_date = start_date + timedelta(days=days)

    if settings.has_amadeus_keys:
        try:
            live_options = await _fetch_amadeus_flights(
                origin_code=origin_code,
                dest_code=dest_code,
                departure_date=start_date,
                return_date=return_date,
                travelers=travelers,
                currency=currency,
            )
            if live_options:
                return live_options
        except Exception as exc:
            logger.warning("Amadeus flight lookup failed, using fallback: %s", exc)

    if settings.has_rapidapi_key:
        try:
            live_options = await _fetch_rapidapi_flights(
                origin_code=origin_code,
                dest_code=dest_code,
                departure_date=start_date,
                currency=currency,
            )
            if live_options:
                return live_options
        except Exception as exc:
            logger.warning("RapidAPI flight lookup failed, using fallback: %s", exc)

    return _generate_realistic_flights(
        origin=origin,
        destination=destination,
        start_date=start_date,
        travelers=travelers,
        currency=currency,
    )
