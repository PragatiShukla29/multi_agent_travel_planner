"""Agent 3: Day-Wise Itinerary Agent using LangChain and Gemini."""

from datetime import timedelta
import json
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from backend.schemas import (
    BudgetOutput,
    ItineraryOutput,
    ResearchOutput,
    TripRequest,
    WeatherResponse,
)

ITINERARY_SYSTEM_PROMPT = """You are the Lead Itinerary Architect in a multi-agent travel planning team.
You synthesize destination research, budget constraints, and weather forecasts into an unforgettable, realistic day-by-day travel schedule.

Guidelines:
- Generate EXACTLY {days} days starting from {start_date}.
- Each day MUST include structured morning, afternoon, and evening activity slots with title, description, location, estimated_cost (in {currency}), and a practical transport_tip.
- Adapt activities to the weather forecast (e.g., schedule indoor museums/markets/cafes during high rain probability or peak afternoon heat, and outdoor viewpoints when skies are clearer).
- Incorporate a balanced mix of top attractions, hidden gems, and local food spots from the Research Agent while respecting the daily spending envelope from the Budget Agent.
- Include concise, weather-appropriate packing_tips (4-6 items)."""

ITINERARY_HUMAN_PROMPT = """Build a {days}-day itinerary for {destination} ({start_date} to {end_date}):
- Travelers: {travelers}
- Currency: {currency}
- Interests: {interests}

Weather Forecast Summary:
{weather_summary}

Daily Weather Data:
{daily_weather_json}

Destination Research Output:
{research_json}

Budget Allocation Output:
{budget_json}"""


async def run_itinerary_agent(
    llm: ChatGoogleGenerativeAI,
    request: TripRequest,
    research: ResearchOutput,
    budget_plan: BudgetOutput,
    weather: WeatherResponse,
) -> ItineraryOutput:
    """Execute the Day-Wise Itinerary Agent combining research, budget, and weather."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", ITINERARY_SYSTEM_PROMPT),
            ("human", ITINERARY_HUMAN_PROMPT),
        ]
    )
    structured_llm = llm.with_structured_output(ItineraryOutput)
    chain = prompt | structured_llm

    end_date = request.start_date + timedelta(days=request.days - 1)
    daily_weather_payload = [d.model_dump() for d in weather.daily[: request.days]]

    result = await chain.ainvoke(
        {
            "days": request.days,
            "destination": request.destination,
            "start_date": request.start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "travelers": request.travelers,
            "currency": request.currency,
            "interests": ", ".join(request.interests),
            "weather_summary": weather.summary,
            "daily_weather_json": json.dumps(daily_weather_payload, indent=2),
            "research_json": research.model_dump_json(indent=2),
            "budget_json": budget_plan.model_dump_json(indent=2),
        }
    )
    return ItineraryOutput.model_validate(result)
