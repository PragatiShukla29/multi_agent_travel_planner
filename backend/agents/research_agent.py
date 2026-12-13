"""Agent 1: Destination Research Agent using LangChain and Gemini."""

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from backend.schemas import ResearchOutput, TripRequest

RESEARCH_SYSTEM_PROMPT = """You are an expert Destination Research Specialist for a multi-agent travel planner.
Your job is to research the destination thoroughly for the traveler's exact duration and interests.

Guidelines:
- Recommend 5 to 7 top attractions aligned with the traveler's interests, including realistic estimated entry costs in {currency}.
- Include 3 authentic hidden gems that tourists often miss.
- Provide practical local transport tips (metro/bus cards, ride-share advice, airport transfer options).
- Share brief cultural etiquette notes and 4-5 must-try local dishes/foods.
- Keep descriptions crisp, accurate, and actionable so the Budget and Itinerary agents can build on your output."""

RESEARCH_HUMAN_PROMPT = """Plan destination research for:
- Origin: {origin}
- Destination: {destination}
- Start Date: {start_date}
- Duration: {days} days
- Travelers: {travelers}
- Preferred Currency: {currency}
- Travel Interests: {interests}"""


async def run_research_agent(
    llm: ChatGoogleGenerativeAI,
    request: TripRequest,
) -> ResearchOutput:
    """Execute the Destination Research Agent and return structured research."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", RESEARCH_SYSTEM_PROMPT),
            ("human", RESEARCH_HUMAN_PROMPT),
        ]
    )
    structured_llm = llm.with_structured_output(ResearchOutput)
    chain = prompt | structured_llm

    result = await chain.ainvoke(
        {
            "origin": request.origin,
            "destination": request.destination,
            "start_date": request.start_date.isoformat(),
            "days": request.days,
            "travelers": request.travelers,
            "currency": request.currency,
            "interests": ", ".join(request.interests),
        }
    )
    return ResearchOutput.model_validate(result)
