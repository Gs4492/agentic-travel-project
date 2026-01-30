// static/js/app.js

async function plan() {
  const destinationInput = document.getElementById("destination");
  const startInput = document.getElementById("start");
  const endInput = document.getElementById("end");
  const output = document.getElementById("output");
  const weatherBox = document.getElementById("weather-box");
  const outputContainer = document.getElementById("output-container");
  const planBtn = document.getElementById("plan-btn");

  const destination = destinationInput.value.trim();
  const start = startInput.value;
  const end = endInput.value;

  // Basic validation
  if (!destination) {
    alert("Please enter a destination");
    destinationInput.focus();
    return;
  }
  if (!start || !end) {
    alert("Please select both start and end dates");
    return;
  }
  if (new Date(start) >= new Date(end)) {
    alert("End date must be after start date");
    return;
  }

  // Disable button & show loading
  planBtn.disabled = true;
  planBtn.textContent = "Planning...";
  output.innerHTML = `
    <div class="loading">
      <div class="spinner"></div>
      <p>AI is crafting your winter journey to ${destination} ❄️✨</p>
    </div>
  `;
  weatherBox.innerHTML = "";
  output.style.display = "block";
  outputContainer.scrollIntoView({ behavior: "smooth" });

  try {
    const response = await fetch("/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        destination,
        start_date: start,
        end_date: end,
      }),
    });

    if (!response.ok) {
      throw new Error(`Server responded with ${response.status}`);
    }

    const data = await response.json();

    // ────────────────────────────────────────────────
    // Robust Weather Rendering
    // ────────────────────────────────────────────────
    let weatherHtml = '<div class="weather-card">';

    // Safely get weather string (handle null/undefined/object)
    let weatherText = "Weather data unavailable";
    if (data.weather != null) {
      if (typeof data.weather === "string") {
        weatherText = data.weather.trim();
      } else {
        // If it's object or other type → convert to string safely
        weatherText = String(data.weather).trim() || "Weather data unavailable";
      }
    }

    // Split into current and forecast sections
    const parts = weatherText.split("**7-day forecast**:");

    // Current conditions
    if (parts[0] && parts[0].trim()) {
      let currentPart = parts[0].replace("**Right now**:", "").trim();
      let emoji = "🌡️";
      let tempClass = "";

      // Extract temperature safely
      const tempMatch = currentPart.match(/Temp:? ?([-]?\d+\.?\d*)/i);
      if (tempMatch) {
        const temp = parseFloat(tempMatch[1]);
        if (!isNaN(temp)) {
          if (temp <= -5) {
            emoji = "🥶";
            tempClass = "very-cold";
          } else if (temp <= 5) {
            emoji = "❄️";
            tempClass = "cold";
          } else if (temp <= 12) {
            emoji = "🧥";
            tempClass = "chilly";
          }
        }
      }

      weatherHtml += `
        <h3>${emoji} Current conditions near ${destination}</h3>
        <div class="current-weather ${tempClass}">
          ${currentPart.replace(/\*\*/g, "<strong>").replace(/\*\*/g, "</strong>")}
        </div>
      `;
    }

    // Forecast section
    if (parts[1] && parts[1].trim()) {
      weatherHtml += '<h4>7-Day Forecast</h4><div class="forecast-grid">';

      // Split individual days (look for date patterns)
      const days = parts[1].split(/(?=\d{4}-\d{2}-\d{2}:)/).filter(d => d.trim());

      days.forEach(dayText => {
        const dateMatch = dayText.match(/^(\d{4}-\d{2}-\d{2})/);
        const dateStr = dateMatch ? dateMatch[1] : "";
        const dateObj = dateStr ? new Date(dateStr) : null;
        const dayName = dateObj ? dateObj.toLocaleDateString('en-IN', { weekday: 'short' }) : "N/A";

        let dayEmoji = "🌡️";
        const snowMatch = dayText.match(/Snow\s*([-]?\d+\.?\d*)\s*cm/i);
        const precipMatch = dayText.match(/Precip\s*([-]?\d+\.?\d*)\s*mm/i);
        const tempRangeMatch = dayText.match(/([-]?\d+\.?\d*)°C\s*[-–]\s*([-]?\d+\.?\d*)°C/);

        if (snowMatch && parseFloat(snowMatch[1]) > 0) {
          dayEmoji = "❄️";
        } else if (precipMatch && parseFloat(precipMatch[1]) > 0) {
          dayEmoji = "🌧️";
        } else if (tempRangeMatch) {
          const maxTemp = parseFloat(tempRangeMatch[2]);
          if (!isNaN(maxTemp)) {
            if (maxTemp <= 5) dayEmoji = "🥶";
            else if (maxTemp <= 12) dayEmoji = "🧥";
          }
        }

        // Clean day content (remove date prefix)
        const dayContent = dayText.replace(/^[^:]+:\s*/, '').trim();

        weatherHtml += `
          <div class="forecast-day">
            <div class="day-header">
              <span class="day-name">${dayName}</span>
              <span class="day-date">${dateStr ? dateStr.slice(5) : "N/A"}</span>
            </div>
            <div class="day-emoji">${dayEmoji}</div>
            <div class="day-content">${dayContent.replace(/\s+/g, " ")}</div>
          </div>
        `;
      });

      weatherHtml += '</div>';
    }

    weatherHtml += '</div>';

    weatherBox.innerHTML = weatherHtml || '<p class="muted">No weather information available</p>';

    // Render guide (rich HTML from backend)
    output.innerHTML = data.guide || "<p class='muted'>No detailed guide available.</p>";

    // Optional: destination-based styling
    document.body.dataset.destination = destination.toLowerCase();

  } catch (err) {
    console.error("Planning error:", err);
    output.innerHTML = `
      <div class="error-message">
        <strong>Oops… something went wrong</strong><br>
        ${err.message.includes("fetch") ? "Network issue — please check your connection" : err.message}
      </div>
    `;
  } finally {
    planBtn.disabled = false;
    planBtn.textContent = "Create My Dream Trip";
  }
}

// ────────────────────────────────────────────────
// Event listeners
// ────────────────────────────────────────────────

document.getElementById("plan-btn").addEventListener("click", plan);

document.querySelectorAll("#destination, #start, #end").forEach(input => {
  input.addEventListener("keypress", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      plan();
    }
  });
});