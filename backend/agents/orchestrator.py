"""Collaborative orchestrator coordinating travel services and all 3 Gemini agents."""

import asyncio
from collections.abc import Awaitable, Callable
import time

from langchain_google_genai import ChatGoogleGenerativeAI

from backend.agents.budget_agent import run_budget_agent
from backend.agents.itinerary_agent import run_itinerary_agent
from backend.agents.research_agent import run_research_agent
from backend.config import get_settings
from backend.schemas import OrchestratorMetadata, TripPlanResponse, TripRequest
from backend.services.flight_service import search_flights
from backend.services.hotel_service import search_hotels
from backend.services.weather_service import get_weather_for_city

StageCallback = Callable[[str, str], Awaitable[None]]


class ConfigurationError(Exception):
    """Raised when required model credentials are missing or invalid."""


class TravelPlannerOrchestrator:
    """Coordinates external travel data services and the 3-agent LangChain pipeline."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _create_llm(self) -> ChatGoogleGenerativeAI:
        """Instantiate ChatGoogleGenerativeAI with Gemini 2.5 Flash."""
        if not self.settings.has_gemini_key:
            raise ConfigurationError(
                "GEMINI_API_KEY is missing. Add a valid key to your .env file and restart the server."
            )
        return ChatGoogleGenerativeAI(
            model=self.settings.gemini_model,
            google_api_key=self.settings.gemini_api_key,
            temperature=self.settings.gemini_temperature,
        )

    async def _notify(
        self,
        callback: StageCallback | None,
        stage: str,
        message: str,
    ) -> None:
        """Send an optional progress notification to streaming callers."""
        if callback is not None:
            await callback(stage, message)

    async def plan_trip(
        self,
        request: TripRequest,
        on_stage: StageCallback | None = None,
    ) -> TripPlanResponse:
        """Run the end-to-end collaborative multi-agent trip planning workflow."""
        llm = self._create_llm()
        pipeline_start = time.perf_counter()
        stage_timings: dict[str, float] = {}

        # Stage 0: Fetch real-time weather and flight/hotel options concurrently
        await self._notify(
            on_stage,
            "fetching_data",
            f"Fetching live weather, flights, and stays for {request.destination}...",
        )
        t0 = time.perf_counter()
        weather, flights, hotels = await asyncio.gather(
            get_weather_for_city(request.destination, days=request.days),
            search_flights(
                origin=request.origin,
                destination=request.destination,
                start_date=request.start_date,
                days=request.days,
                travelers=request.travelers,
                currency=request.currency,
            ),
            search_hotels(
                destination=request.destination,
                start_date=request.start_date,
                days=request.days,
                travelers=request.travelers,
                currency=request.currency,
            ),
        )
        stage_timings["data_services"] = round(time.perf_counter() - t0, 2)

        # Stage 1: Destination Research Agent
        await self._notify(
            on_stage,
            "researching",
            f"Research Agent exploring top attractions & hidden gems in {request.destination}...",
        )
        t1 = time.perf_counter()
        research = await run_research_agent(llm=llm, request=request)
        stage_timings["research_agent"] = round(time.perf_counter() - t1, 2)

        # Stage 2: Budget Allocation Agent (uses flights, hotels, and research context)
        await self._notify(
            on_stage,
            "budgeting",
            "Budget Agent optimizing flights, stays, food, and activity splits...",
        )
        t2 = time.perf_counter()
        budget_plan = await run_budget_agent(
            llm=llm,
            request=request,
            flights=flights,
            hotels=hotels,
            research=research,
        )
        stage_timings["budget_agent"] = round(time.perf_counter() - t2, 2)

        # Stage 3: Day-Wise Itinerary Agent (synthesizes research, budget & weather)
        await self._notify(
            on_stage,
            "building_itinerary",
            f"Itinerary Agent crafting your {request.days}-day weather-aware schedule...",
        )
        t3 = time.perf_counter()
        itinerary = await run_itinerary_agent(
            llm=llm,
            request=request,
            research=research,
            budget_plan=budget_plan,
            weather=weather,
        )
        stage_timings["itinerary_agent"] = round(time.perf_counter() - t3, 2)

        total_elapsed = round(time.perf_counter() - pipeline_start, 2)
        metadata = OrchestratorMetadata(
            execution_time_seconds=total_elapsed,
            stage_timings=stage_timings,
            model_used=self.settings.gemini_model,
            agents_executed=[
                "DestinationResearchAgent",
                "BudgetAllocationAgent",
                "DayWiseItineraryAgent",
            ],
        )

        return TripPlanResponse(
            request=request,
            weather=weather,
            flights=flights,
            hotels=hotels,
            research=research,
            budget_plan=budget_plan,
            itinerary=itinerary,
            metadata=metadata,
        )
