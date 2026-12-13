"""Pydantic request, domain, agent output, and response schemas."""

from datetime import date
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class TripRequest(BaseModel):
    """Input payload for POST /api/plan-trip."""

    origin: str = Field(..., min_length=2, max_length=100, description="Departure city")
    destination: str = Field(..., min_length=2, max_length=100, description="Destination city")
    start_date: date = Field(..., description="Trip start date (YYYY-MM-DD)")
    days: int = Field(..., ge=1, le=14, description="Trip duration in days (1-14)")
    budget: float = Field(..., gt=0, description="Total trip budget")
    currency: Literal["INR", "USD"] = Field(default="INR", description="Currency code")
    travelers: int = Field(default=1, ge=1, le=20, description="Number of travelers")
    interests: list[str] = Field(
        default_factory=lambda: ["culture", "food", "sightseeing"],
        description="Travel interests and preferences",
    )

    @field_validator("origin", "destination")
    @classmethod
    def clean_city_name(cls, value: str) -> str:
        """Trim excess whitespace from city names."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("City name must be at least 2 characters long.")
        return cleaned

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> str:
        """Normalize currency strings to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("interests", mode="before")
    @classmethod
    def normalize_interests(cls, value: Any) -> list[str]:
        """Accept either a list of strings or a comma-separated string."""
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
            return items or ["culture", "food", "sightseeing"]
        if isinstance(value, list):
            items = [str(item).strip() for item in value if str(item).strip()]
            return items or ["culture", "food", "sightseeing"]
        return ["culture", "food", "sightseeing"]


class DailyWeather(BaseModel):
    """Daily weather forecast entry."""

    date: str
    temp_max: float
    temp_min: float
    precipitation_probability: int = 0
    weather_code: int = 0
    condition: str
    wind_speed_max: float = 0.0


class WeatherResponse(BaseModel):
    """Structured weather response from Open-Meteo API."""

    city: str
    country: str = ""
    latitude: float
    longitude: float
    timezone: str = "UTC"
    current_temp: float | None = None
    current_condition: str = "Clear"
    daily: list[DailyWeather] = Field(default_factory=list)
    summary: str = ""


class FlightOption(BaseModel):
    """Flight option returned by live API or realistic estimator."""

    airline: str
    flight_number: str
    origin: str
    destination: str
    departure_time: str
    arrival_time: str
    duration: str
    stops: int = 0
    price: float
    currency: str
    source: Literal["live", "estimated"] = "estimated"


class HotelOption(BaseModel):
    """Hotel option returned by live API or realistic estimator."""

    name: str
    rating: float
    area: str
    price_per_night: float
    total_price: float
    currency: str
    amenities: list[str] = Field(default_factory=list)
    source: Literal["live", "estimated"] = "estimated"


class Attraction(BaseModel):
    """Recommended destination attraction."""

    name: str
    category: str
    description: str
    best_time: str
    estimated_cost: str


class HiddenGem(BaseModel):
    """Off-the-beaten-path local recommendation."""

    name: str
    description: str
    why_visit: str


class ResearchOutput(BaseModel):
    """Structured output from the Destination Research Agent."""

    destination_overview: str
    top_attractions: list[Attraction] = Field(default_factory=list)
    hidden_gems: list[HiddenGem] = Field(default_factory=list)
    local_transport_tips: list[str] = Field(default_factory=list)
    cultural_notes: list[str] = Field(default_factory=list)
    local_food_must_try: list[str] = Field(default_factory=list)


class BudgetCategory(BaseModel):
    """Single category in the budget allocation breakdown."""

    category: str
    allocated_amount: float
    percentage: float
    notes: str


class BudgetOutput(BaseModel):
    """Structured output from the Budget Allocation Agent."""

    total_budget: float
    currency: str
    travelers: int
    per_person_budget: float
    is_budget_tight: bool = False
    breakdown: list[BudgetCategory] = Field(default_factory=list)
    cost_saving_tips: list[str] = Field(default_factory=list)
    summary: str


class ActivitySlot(BaseModel):
    """Morning, afternoon, or evening itinerary activity."""

    title: str
    description: str
    location: str
    estimated_cost: str
    transport_tip: str


class DayPlan(BaseModel):
    """Full day plan generated by the Day-Wise Itinerary Agent."""

    day_number: int
    date: str
    theme: str
    weather_note: str
    morning: ActivitySlot
    afternoon: ActivitySlot
    evening: ActivitySlot
    estimated_day_cost: float


class ItineraryOutput(BaseModel):
    """Structured output from the Day-Wise Itinerary Agent."""

    trip_title: str
    days: list[DayPlan] = Field(default_factory=list)
    packing_tips: list[str] = Field(default_factory=list)


class OrchestratorMetadata(BaseModel):
    """Execution telemetry from the multi-agent orchestrator."""

    execution_time_seconds: float
    stage_timings: dict[str, float] = Field(default_factory=dict)
    model_used: str
    agents_executed: list[str] = Field(default_factory=list)


class TripPlanResponse(BaseModel):
    """Complete response payload for POST /api/plan-trip."""

    request: TripRequest
    weather: WeatherResponse
    flights: list[FlightOption]
    hotels: list[HotelOption]
    research: ResearchOutput
    budget_plan: BudgetOutput
    itinerary: ItineraryOutput
    metadata: OrchestratorMetadata
