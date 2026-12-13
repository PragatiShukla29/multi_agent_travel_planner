"""FastAPI entry point serving API routes and frontend static assets."""

import asyncio
import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.agents.orchestrator import ConfigurationError, TravelPlannerOrchestrator
from backend.config import get_settings
from backend.schemas import TripPlanResponse, TripRequest, WeatherResponse
from backend.services.weather_service import WeatherServiceError, get_weather_for_city

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Collaborative multi-agent travel planner built with FastAPI, LangChain, and Google Gemini.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health_check() -> dict[str, object]:
    """Return service health and configuration readiness."""
    current_settings = get_settings()
    return {
        "status": "ok",
        "app": current_settings.app_name,
        "version": current_settings.app_version,
        "gemini_configured": current_settings.has_gemini_key,
        "model": current_settings.gemini_model,
    }


@app.get("/api/weather/{city}", response_model=WeatherResponse)
async def get_city_weather(
    city: str,
    days: int = Query(default=7, ge=1, le=16, description="Number of forecast days"),
) -> WeatherResponse:
    """Fetch real-time weather and forecast for a city using Open-Meteo."""
    try:
        return await get_weather_for_city(city=city, days=days)
    except WeatherServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.post("/api/plan-trip", response_model=TripPlanResponse)
async def plan_trip(request: TripRequest) -> TripPlanResponse:
    """Run the 3-agent travel planning pipeline and return the complete trip plan."""
    orchestrator = TravelPlannerOrchestrator()
    try:
        return await orchestrator.plan_trip(request)
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except WeatherServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        logger.exception("Trip planning failed unexpectedly")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate travel plan: {exc}",
        ) from exc


@app.post("/api/plan-trip/stream")
async def plan_trip_stream(request: TripRequest) -> StreamingResponse:
    """Stream real-time agent stage progress and the final TripPlanResponse via SSE."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    orchestrator = TravelPlannerOrchestrator()

    def format_sse(event: str, data: dict[str, object]) -> str:
        return f"event: {event}\ndata: {json.dumps(data)}\n\n"

    async def on_stage(stage: str, message: str) -> None:
        await queue.put(format_sse("stage", {"stage": stage, "message": message}))

    async def runner() -> None:
        try:
            plan = await orchestrator.plan_trip(request, on_stage=on_stage)
            await queue.put(
                format_sse("result", plan.model_dump(mode="json"))
            )
        except ConfigurationError as exc:
            await queue.put(format_sse("error", {"detail": str(exc), "status": 503}))
        except WeatherServiceError as exc:
            await queue.put(
                format_sse("error", {"detail": exc.message, "status": exc.status_code})
            )
        except Exception as exc:
            logger.exception("Streaming trip planning failed")
            await queue.put(
                format_sse(
                    "error",
                    {"detail": f"Failed to generate travel plan: {exc}", "status": 500},
                )
            )
        finally:
            await queue.put(None)

    async def event_generator():
        task = asyncio.create_task(runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


if FRONTEND_DIR.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )
