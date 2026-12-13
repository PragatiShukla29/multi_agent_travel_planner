const STAGE_ORDER = ["fetching_data", "researching", "budgeting", "building_itinerary"];

const tripForm = document.getElementById("trip-form");
const submitBtn = document.getElementById("plan-submit-btn");
const progressSection = document.getElementById("progress-section");
const progressStatusText = document.getElementById("progress-status-text");
const errorBanner = document.getElementById("error-banner");
const resultsContainer = document.getElementById("results-container");
const apiStatusBadge = document.getElementById("api-status-badge");
const interestsInput = document.getElementById("interests-input");
const interestChips = document.querySelectorAll("#interest-chips .chip");
const weatherLookupInput = document.getElementById("weather-lookup-input");
const weatherLookupBtn = document.getElementById("weather-lookup-btn");
const quickWeatherResult = document.getElementById("quick-weather-result");

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatMoney(amount, currency) {
  const num = Number(amount || 0);
  const symbol = currency === "INR" ? "₹" : "$";
  return `${symbol}${num.toLocaleString(currency === "INR" ? "en-IN" : "en-US", {
    maximumFractionDigits: currency === "INR" ? 0 : 2,
  })}`;
}

function setDefaultStartDate() {
  const dateInput = document.getElementById("start_date");
  const target = new Date();
  target.setDate(target.getDate() + 7);
  dateInput.value = target.toISOString().split("T")[0];
}

async function checkHealth() {
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) throw new Error("Health check failed");
    const data = await resp.json();
    if (data.gemini_configured) {
      apiStatusBadge.textContent = `Gemini Ready (${data.model})`;
      apiStatusBadge.className = "pill-badge";
    } else {
      apiStatusBadge.textContent = "GEMINI_API_KEY missing in .env";
      apiStatusBadge.className = "pill-badge pill-warn";
    }
  } catch {
    apiStatusBadge.textContent = "Backend unreachable";
    apiStatusBadge.className = "pill-badge pill-warn";
  }
}

function syncInterestsInputFromChips() {
  const active = Array.from(interestChips)
    .filter((chip) => chip.classList.contains("active"))
    .map((chip) => chip.dataset.interest);
  interestsInput.value = active.join(", ");
}

interestChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    chip.classList.toggle("active");
    syncInterestsInputFromChips();
  });
});

async function handleQuickWeatherLookup() {
  const city = weatherLookupInput.value.trim();
  if (!city) return;
  quickWeatherResult.textContent = `Checking live weather for ${city}...`;
  quickWeatherResult.classList.remove("muted");

  try {
    const resp = await fetch(`/api/weather/${encodeURIComponent(city)}?days=5`);
    const data = await resp.json();
    if (!resp.ok) {
      quickWeatherResult.textContent = data.detail || "Could not fetch weather.";
      return;
    }
    const tempText = data.current_temp !== null ? `${data.current_temp}°C` : "";
    quickWeatherResult.innerHTML = `<strong>${escapeHtml(data.city)}, ${escapeHtml(
      data.country
    )}</strong>: ${escapeHtml(tempText)} ${escapeHtml(data.current_condition)} — ${escapeHtml(
      data.summary
    )}`;
  } catch {
    quickWeatherResult.textContent = "Network error while contacting weather endpoint.";
  }
}

weatherLookupBtn.addEventListener("click", handleQuickWeatherLookup);
weatherLookupInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    handleQuickWeatherLookup();
  }
});

function updatePipelineStage(activeStage, message) {
  const activeIndex = STAGE_ORDER.indexOf(activeStage);
  progressStatusText.textContent = message || "Running agents...";

  document.querySelectorAll(".pipeline-step").forEach((el) => {
    const stepName = el.dataset.step;
    const stepIndex = STAGE_ORDER.indexOf(stepName);
    el.classList.remove("active", "done");

    if (activeStage === "complete" || stepIndex < activeIndex) {
      el.classList.add("done");
    } else if (stepIndex === activeIndex) {
      el.classList.add("active");
    }
  });
}

function showError(message) {
  errorBanner.textContent = message;
  errorBanner.classList.remove("hidden");
}

function clearError() {
  errorBanner.classList.add("hidden");
  errorBanner.textContent = "";
}

function renderSummaryStrip(data) {
  const strip = document.getElementById("summary-strip");
  const timings = data.metadata.stage_timings || {};
  const pills = Object.entries(timings)
    .map(([name, sec]) => `<span class="timing-pill">${escapeHtml(name)}: ${sec}s</span>`)
    .join("");

  strip.innerHTML = `
    <div>
      <h2>${escapeHtml(data.itinerary.trip_title)}</h2>
      <div class="sub">
        ${escapeHtml(data.request.origin)} → ${escapeHtml(data.request.destination)} ·
        ${data.request.days} days · ${data.request.travelers} traveler(s) ·
        Total Time: ${data.metadata.execution_time_seconds}s
      </div>
    </div>
    <div class="timing-pills">${pills}</div>
  `;
}

function renderWeatherCard(weather) {
  const card = document.getElementById("weather-card");
  const currentTemp = weather.current_temp !== null ? `${weather.current_temp}°C` : "N/A";
  const dailyHtml = (weather.daily || [])
    .slice(0, 7)
    .map(
      (day) => `
      <div class="weather-day-pill">
        <strong>${escapeHtml(day.date)}</strong>
        <div>${Math.round(day.temp_min)}°–${Math.round(day.temp_max)}°C</div>
        <div class="muted">${escapeHtml(day.condition)}</div>
        <div class="muted">Rain: ${day.precipitation_probability}%</div>
      </div>`
    )
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Real-Time Weather (${escapeHtml(weather.city)})</h3>
      <span class="pill-badge">Open-Meteo Live</span>
    </div>
    <div class="weather-hero">
      <div>
        <div class="weather-temp">${escapeHtml(currentTemp)}</div>
        <div>${escapeHtml(weather.current_condition)}</div>
      </div>
      <div class="muted" style="text-align:right; font-size:0.84rem;">
        ${escapeHtml(weather.country)}<br/>${escapeHtml(weather.timezone)}
      </div>
    </div>
    <p class="muted" style="font-size:0.88rem; margin:0;">${escapeHtml(weather.summary)}</p>
    <div class="daily-weather-grid">${dailyHtml}</div>
  `;
}

function renderBudgetCard(budget) {
  const card = document.getElementById("budget-card");
  const tightBadge = budget.is_budget_tight
    ? `<span class="pill-badge pill-warn">Tight Budget Alert</span>`
    : `<span class="pill-badge">Balanced Allocation</span>`;

  const breakdownHtml = (budget.breakdown || [])
    .map(
      (item) => `
      <div class="budget-item">
        <div class="budget-item-top">
          <span>${escapeHtml(item.category)}</span>
          <span>${formatMoney(item.allocated_amount, budget.currency)} (${item.percentage.toFixed(1)}%)</span>
        </div>
        <div class="progress-track">
          <div class="progress-fill" style="width:${Math.min(100, Math.max(4, item.percentage))}%"></div>
        </div>
        <div class="budget-note">${escapeHtml(item.notes)}</div>
      </div>`
    )
    .join("");

  const tipsHtml = (budget.cost_saving_tips || [])
    .map((tip) => `<li>${escapeHtml(tip)}</li>`)
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Smart Budget Split (${formatMoney(budget.total_budget, budget.currency)})</h3>
      ${tightBadge}
    </div>
    <p class="muted" style="font-size:0.88rem; margin-top:0;">
      Per person: <strong>${formatMoney(budget.per_person_budget, budget.currency)}</strong> · ${escapeHtml(budget.summary)}
    </p>
    <div class="budget-list">${breakdownHtml}</div>
    <ul class="tips-list">${tipsHtml}</ul>
  `;
}

function renderFlightsCard(flights) {
  const card = document.getElementById("flights-card");
  const itemsHtml = (flights || [])
    .map(
      (f) => `
      <div class="option-card">
        <div class="option-top">
          <div>
            <strong>${escapeHtml(f.airline)} (${escapeHtml(f.flight_number)})</strong>
            <div class="option-meta">${escapeHtml(f.origin)} → ${escapeHtml(f.destination)} · ${f.departure_time} – ${f.arrival_time}</div>
          </div>
          <div class="option-price">${formatMoney(f.price, f.currency)}</div>
        </div>
        <div class="tag-row">
          <span class="tag">${escapeHtml(f.duration)}</span>
          <span class="tag">${f.stops === 0 ? "Non-stop" : `${f.stops} stop`}</span>
          <span class="tag">${f.source === "live" ? "Live API" : "Estimated"}</span>
        </div>
      </div>`
    )
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Flight Options</h3>
      <span class="pill-badge pill-secondary">Group Round-Trip</span>
    </div>
    <div class="option-stack">${itemsHtml}</div>
  `;
}

function renderHotelsCard(hotels) {
  const card = document.getElementById("hotels-card");
  const itemsHtml = (hotels || [])
    .map(
      (h) => `
      <div class="option-card">
        <div class="option-top">
          <div>
            <strong>${escapeHtml(h.name)}</strong>
            <div class="option-meta">★ ${h.rating} · ${escapeHtml(h.area)}</div>
          </div>
          <div class="option-price">
            ${formatMoney(h.total_price, h.currency)}
            <div class="option-meta" style="text-align:right;">${formatMoney(h.price_per_night, h.currency)}/night</div>
          </div>
        </div>
        <div class="tag-row">
          ${(h.amenities || []).map((a) => `<span class="tag">${escapeHtml(a)}</span>`).join("")}
          <span class="tag">${h.source === "live" ? "Live API" : "Estimated"}</span>
        </div>
      </div>`
    )
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Recommended Stays</h3>
      <span class="pill-badge pill-secondary">Tiered Options</span>
    </div>
    <div class="option-stack">${itemsHtml}</div>
  `;
}

function renderResearchCard(research) {
  const card = document.getElementById("research-card");
  const attractionsHtml = (research.top_attractions || [])
    .map(
      (a) => `
      <div class="mini-card">
        <h4>${escapeHtml(a.name)}</h4>
        <div class="tag-row" style="margin:4px 0 6px;">
          <span class="tag">${escapeHtml(a.category)}</span>
          <span class="tag">${escapeHtml(a.best_time)}</span>
          <span class="tag">${escapeHtml(a.estimated_cost)}</span>
        </div>
        <p>${escapeHtml(a.description)}</p>
      </div>`
    )
    .join("");

  const gemsHtml = (research.hidden_gems || [])
    .map(
      (g) => `
      <div class="mini-card">
        <h4>${escapeHtml(g.name)}</h4>
        <p>${escapeHtml(g.description)}</p>
        <p style="margin-top:6px; color:var(--primary);"><strong>Why visit:</strong> ${escapeHtml(g.why_visit)}</p>
      </div>`
    )
    .join("");

  const foodTags = (research.local_food_must_try || [])
    .map((f) => `<span class="tag">${escapeHtml(f)}</span>`)
    .join("");

  const transportTips = (research.local_transport_tips || [])
    .map((t) => `<li>${escapeHtml(t)}</li>`)
    .join("");

  const culturalNotes = (research.cultural_notes || [])
    .map((n) => `<li>${escapeHtml(n)}</li>`)
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Destination Research &amp; Local Intelligence</h3>
      <span class="pill-badge">Research Agent</span>
    </div>
    <p class="muted" style="margin-top:0;">${escapeHtml(research.destination_overview)}</p>

    <h4 style="margin:14px 0 6px;">Top Attractions</h4>
    <div class="research-grid">${attractionsHtml}</div>

    <h4 style="margin:16px 0 6px;">Hidden Gems</h4>
    <div class="research-grid">${gemsHtml}</div>

    <div class="two-col-dashboard" style="margin-top:16px;">
      <div>
        <h4>Local Transport Tips</h4>
        <ul class="tips-list">${transportTips}</ul>
      </div>
      <div>
        <h4>Cultural Notes &amp; Must-Try Food</h4>
        <ul class="tips-list">${culturalNotes}</ul>
        <div class="tag-row" style="margin-top:10px;">${foodTags}</div>
      </div>
    </div>
  `;
}

function renderSlot(label, cssClass, slot) {
  return `
    <div class="slot-box">
      <span class="slot-label ${cssClass}">${label}</span>
      <h4>${escapeHtml(slot.title)}</h4>
      <p>${escapeHtml(slot.description)}</p>
      <div class="slot-footer">
        <div><strong>Location:</strong> ${escapeHtml(slot.location)}</div>
        <div><strong>Est. Cost:</strong> ${escapeHtml(slot.estimated_cost)}</div>
        <div><strong>Transit:</strong> ${escapeHtml(slot.transport_tip)}</div>
      </div>
    </div>
  `;
}

function renderItineraryCard(itinerary, currency) {
  const card = document.getElementById("itinerary-card");
  const daysHtml = (itinerary.days || [])
    .map(
      (day) => `
      <div class="day-card">
        <div class="day-header">
          <div>
            <h4>Day ${day.day_number}: ${escapeHtml(day.theme)}</h4>
            <div class="muted" style="font-size:0.84rem;">${escapeHtml(day.date)} · ${escapeHtml(day.weather_note)}</div>
          </div>
          <span class="pill-badge">Est. Day Cost: ${formatMoney(day.estimated_day_cost, currency)}</span>
        </div>
        <div class="slots-grid">
          ${renderSlot("Morning", "slot-morning", day.morning)}
          ${renderSlot("Afternoon", "slot-afternoon", day.afternoon)}
          ${renderSlot("Evening", "slot-evening", day.evening)}
        </div>
      </div>`
    )
    .join("");

  const packingTags = (itinerary.packing_tips || [])
    .map((tip) => `<span class="tag">${escapeHtml(tip)}</span>`)
    .join("");

  card.innerHTML = `
    <div class="section-title">
      <h3>Day-by-Day Itinerary</h3>
      <span class="pill-badge">Itinerary Agent</span>
    </div>
    <div class="days-stack">${daysHtml}</div>
    <div style="margin-top:16px;">
      <h4>Weather-Smart Packing Checklist</h4>
      <div class="tag-row">${packingTags}</div>
    </div>
  `;
}

function renderResults(plan) {
  renderSummaryStrip(plan);
  renderWeatherCard(plan.weather);
  renderBudgetCard(plan.budget_plan);
  renderFlightsCard(plan.flights);
  renderHotelsCard(plan.hotels);
  renderResearchCard(plan.research);
  renderItineraryCard(plan.itinerary, plan.request.currency);
  resultsContainer.classList.remove("hidden");
}

tripForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  resultsContainer.classList.add("hidden");
  progressSection.classList.remove("hidden");
  submitBtn.disabled = true;
  updatePipelineStage("fetching_data", "Starting multi-agent orchestrator...");

  const payload = {
    origin: document.getElementById("origin").value.trim(),
    destination: document.getElementById("destination").value.trim(),
    start_date: document.getElementById("start_date").value,
    days: Number(document.getElementById("days").value),
    travelers: Number(document.getElementById("travelers").value),
    budget: Number(document.getElementById("budget").value),
    currency: document.getElementById("currency").value,
    interests: interestsInput.value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
  };

  try {
    const response = await fetch("/api/plan-trip/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok || !response.body) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `Server responded with status ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        const lines = block.split("\n");
        let eventType = "message";
        let dataLine = "";

        for (const line of lines) {
          if (line.startsWith("event:")) eventType = line.slice(6).trim();
          if (line.startsWith("data:")) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;

        const parsed = JSON.parse(dataLine);
        if (eventType === "stage") {
          updatePipelineStage(parsed.stage, parsed.message);
        } else if (eventType === "result") {
          finalResult = parsed;
          updatePipelineStage("complete", "All 3 agents completed successfully!");
        } else if (eventType === "error") {
          throw new Error(parsed.detail || "Trip planning error");
        }
      }
    }

    if (finalResult) {
      renderResults(finalResult);
      progressSection.classList.add("hidden");
    } else {
      throw new Error("Stream closed without returning a trip plan.");
    }
  } catch (err) {
    progressSection.classList.add("hidden");
    showError(err.message || "Unexpected error generating travel plan.");
  } finally {
    submitBtn.disabled = false;
  }
});

setDefaultStartDate();
checkHealth();
