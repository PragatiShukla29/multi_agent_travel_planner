"""Agent 2: Budget Allocation Agent using LangChain and Gemini."""

import json
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from backend.schemas import (
    BudgetOutput,
    FlightOption,
    HotelOption,
    ResearchOutput,
    TripRequest,
)

BUDGET_SYSTEM_PROMPT = """You are a meticulous Travel Budget Strategist in a multi-agent travel planning pipeline.
Your role is to allocate the traveler's total budget realistically across core travel categories using live/estimated flight and hotel quotes plus destination research context.

Guidelines:
- Always calculate in {currency} for {travelers} traveler(s) over {days} days.
- Create a clear category-wise breakdown covering: Flights, Accommodation, Food & Dining, Local Transit, Activities & Tickets, and Emergency / Miscellaneous Buffer.
- Ensure the allocated_amount values sum to the total budget ({budget} {currency}) and percentages sum to ~100%.
- Compare total budget against the supplied flight and hotel quotes; set is_budget_tight=true if the budget is constrained relative to estimated travel and stay costs, and explain smart trade-offs.
- Provide 4 to 6 concrete, destination-specific cost-saving tips."""

BUDGET_HUMAN_PROMPT = """Create a smart budget allocation for this trip:
- Origin: {origin} -> Destination: {destination}
- Duration: {days} days | Travelers: {travelers}
- Total Budget: {budget} {currency}
- Interests: {interests}

Flight Options (round-trip group estimates in {currency}):
{flights_json}

Hotel Options (total stay estimates in {currency}):
{hotels_json}

Key Attractions & Estimated Costs from Research Agent:
{attractions_summary}"""


async def run_budget_agent(
    llm: ChatGoogleGenerativeAI,
    request: TripRequest,
    flights: list[FlightOption],
    hotels: list[HotelOption],
    research: ResearchOutput,
) -> BudgetOutput:
    """Execute the Budget Allocation Agent and return a structured budget plan."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", BUDGET_SYSTEM_PROMPT),
            ("human", BUDGET_HUMAN_PROMPT),
        ]
    )
    structured_llm = llm.with_structured_output(BudgetOutput)
    chain = prompt | structured_llm

    flights_summary = [
        {
            "airline": f.airline,
            "stops": f.stops,
            "price": f.price,
            "currency": f.currency,
            "source": f.source,
        }
        for f in flights
    ]
    hotels_summary = [
        {
            "name": h.name,
            "rating": h.rating,
            "price_per_night": h.price_per_night,
            "total_price": h.total_price,
            "currency": h.currency,
            "source": h.source,
        }
        for h in hotels
    ]
    attractions_lines = [
        f"- {a.name} ({a.category}): {a.estimated_cost}"
        for a in research.top_attractions[:6]
    ]

    result = await chain.ainvoke(
        {
            "origin": request.origin,
            "destination": request.destination,
            "days": request.days,
            "travelers": request.travelers,
            "budget": request.budget,
            "currency": request.currency,
            "interests": ", ".join(request.interests),
            "flights_json": json.dumps(flights_summary, indent=2),
            "hotels_json": json.dumps(hotels_summary, indent=2),
            "attractions_summary": "\n".join(attractions_lines) or "Standard sightseeing costs",
        }
    )
    return BudgetOutput.model_validate(result)
