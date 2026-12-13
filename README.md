# Multi-Agent Travel Planner

A full-stack, GitHub-ready travel planning application powered by **FastAPI**, **LangChain**, and **Google Gemini (`gemini-2.5-flash`)**. Three specialized AI agents collaborate with real-time weather, flight, and hotel data services to generate an actionable, budget-aware, day-by-day travel itinerary in seconds.

## Why Multi-Agent Architecture?

Traditional trip planning requires juggling dozens of browser tabs—attraction blogs, transit guides, flight/hotel pricing spreadsheets, and weather forecasts—before manually stitching everything into a daily schedule.

This project splits that cognitive load across **three specialized LangChain agents** coordinated by a central orchestrator:

1. **Destination Research Agent (`research_agent.py`)** — Curates top attractions tailored to your interests, uncovers hidden gems, summarizes local transport tips, cultural etiquette, and must-try foods.
2. **Budget Allocation Agent (`budget_agent.py`)** — Combines your total budget (`INR` or `USD`), traveler count, live/estimated flight & hotel quotes, and attraction costs to produce a realistic category-wise breakdown and cost-saving tips.
3. **Day-Wise Itinerary Agent (`itinerary_agent.py`)** — Synthesizes outputs from the Research Agent, Budget Agent, and live **Open-Meteo** weather forecasts into a structured Morning / Afternoon / Evening schedule with weather-adapted activities and packing tips.

By passing structured Pydantic context sequentially between specialized agents (while fetching weather, flight, and hotel data concurrently), the pipeline cuts hours of manual research and spreadsheet balancing down to a single ~10–20 second workflow.

## Architecture Overview

```text
User Form (Frontend)
   │
   ▼  POST /api/plan-trip  (or /api/plan-trip/stream for live SSE progress)
FastAPI Backend (backend/main.py)
   │
   ▼
TravelPlannerOrchestrator (backend/agents/orchestrator.py)
   ├──► Concurrent Data Sync (asyncio.gather)
   │      ├── weather_service.py  ──► Open-Meteo Geocoding + Forecast API (keyless)
   │      ├── flight_service.py   ──► Amadeus / RapidAPI (or realistic route estimator)
   │      └── hotel_service.py    ──► RapidAPI Booking (or realistic tiered estimator)
   │
   ├──► Stage 1: DestinationResearchAgent (Gemini 2.5 Flash + Structured Output)
   ├──► Stage 2: BudgetAllocationAgent    (Gemini 2.5 Flash + Structured Output)
   └──► Stage 3: DayWiseItineraryAgent    (Gemini 2.5 Flash + Structured Output)
```

## Project Structure

```text
multi-agent-travel-planner/
├── backend/
│   ├── __init__.py
│   ├── main.py                  # FastAPI entry point + serves frontend static files
│   ├── config.py                # Environment variables & API key settings
│   ├── schemas.py               # Pydantic request/response & agent output models
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── research_agent.py    # Agent 1: Destination attractions, culture, local tips
│   │   ├── budget_agent.py      # Agent 2: Smart budget split (flights, stay, food, transit)
│   │   ├── itinerary_agent.py   # Agent 3: Day-by-day schedule combining research, budget & weather
│   │   └── orchestrator.py      # Collaborative LangChain pipeline coordinating all 3 agents
│   └── services/
│       ├── __init__.py
│       ├── weather_service.py   # Real-time weather via Open-Meteo API (no API key needed)
│       ├── flight_service.py    # Flight search via Amadeus/RapidAPI with realistic fallback data
│       └── hotel_service.py     # Hotel search via RapidAPI with realistic fallback data
├── frontend/
│   ├── index.html               # Clean, modern travel planner UI
│   ├── style.css                # Responsive card-based styling
│   └── app.js                   # SSE/fetch API calls, loading states, and dynamic rendering
├── .env.example                 # Template for GEMINI_API_KEY and optional travel API keys
├── .gitignore                   # Ignore .env, venv, __pycache__, .DS_Store
├── requirements.txt             # Python dependencies
└── README.md                    # Documentation
```

## Key Features

- **Collaborative 3-Agent Pipeline:** Typed Pydantic schemas (`with_structured_output`) ensure clean handoffs between Research, Budget, and Itinerary agents.
- **Zero-Key Real-Time Weather:** Uses the free Open-Meteo Geocoding + Forecast API out of the box (`GET /api/weather/{city}`).
- **Resilient Flight & Hotel Services:** Uses `httpx` async requests when `AMADEUS_API_KEY` or `RAPIDAPI_KEY` are configured, and seamlessly falls back to route- and date-aware estimates so demos never crash.
- **Live Pipeline Progress:** Server-Sent Events (`POST /api/plan-trip/stream`) drive the UI progress indicator (`Live Data Sync -> Researching -> Budgeting -> Building Itinerary`), alongside a standard REST endpoint (`POST /api/plan-trip`).
- **Single-Command Launch:** FastAPI serves the static frontend directly at `http://127.0.0.1:8000`.

## Setup & Installation

### 1. Clone and create a virtual environment

```bash
git clone <your-repo-url>
cd multi-agent-travel-planner
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env` and add your Google Gemini API key:

```bash
cp .env.example .env
```

Edit `.env`:

```env
GEMINI_API_KEY=your_actual_gemini_api_key
```

> **Note:** `AMADEUS_API_KEY`, `AMADEUS_API_SECRET`, and `RAPIDAPI_KEY` are optional. If left blank, the backend automatically supplies realistic flight and hotel estimates.

### 4. Run the application

```bash
uvicorn backend.main:app --reload
```

Open your browser at:
- **Web UI:** [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive API Docs (Swagger):** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns server status and Gemini configuration readiness |
| `GET` | `/api/weather/{city}?days=7` | Real-time weather & multi-day forecast via Open-Meteo |
| `POST` | `/api/plan-trip` | Runs the full multi-agent pipeline and returns `TripPlanResponse` JSON |
| `POST` | `/api/plan-trip/stream` | Streams live SSE stage updates followed by the final `TripPlanResponse` |

### Example `POST /api/plan-trip` Payload

```json
{
  "origin": "Mumbai",
  "destination": "Jaipur",
  "start_date": "2026-12-20",
  "days": 4,
  "travelers": 2,
  "budget": 45000,
  "currency": "INR",
  "interests": ["Culture & Heritage", "Local Food", "Hidden Gems"]
}
```
