import os
from dotenv import load_dotenv
from ddgs import DDGS
import requests
from concurrent.futures import ThreadPoolExecutor

from langgraph.graph import StateGraph, END
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from typing import TypedDict

# ────────────────────────────────────────────────
# Load environment
# ────────────────────────────────────────────────

load_dotenv()

# ────────────────────────────────────────────────
# LLM (your current 8B instruct model)
# ────────────────────────────────────────────────

llm: BaseChatModel = ChatOpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.getenv("NVIDIA_API_KEY"),
    model="meta/llama-3.1-8b-instruct",
    temperature=0.1,
    max_tokens=900,
    timeout=90,
)

# ────────────────────────────────────────────────
# State
# ────────────────────────────────────────────────

class TravelState(TypedDict):
    destination: str
    start_date: str
    end_date: str
    research: str
    weather_snapshot: str
    formatted_output: str

# ────────────────────────────────────────────────
# Tools
# ────────────────────────────────────────────────

def geocode_destination(destination: str) -> tuple[float, float]:
    """Free geocoding with Nominatim - no key needed"""
    try:
        query = destination.strip() + ", India"  # bias toward India
        url = f"https://nominatim.openstreetmap.org/search?q={query}&format=json&limit=1"
        headers = {"User-Agent": "AgenticTravelPlanner/1.0"}
        r = requests.get(url, headers=headers, timeout=6)
        r.raise_for_status()
        data = r.json()
        if data:
            lat = float(data[0]["lat"])
            lon = float(data[0]["lon"])
            return lat, lon
    except Exception:
        pass
    # Global fallback (equator or something neutral)
    return 34.0837, 74.7973  # Srinagar as last resort


def web_search(query: str, max_results: int = 7) -> str:
    try:
        with DDGS() as ddgs:
            results = ddgs.text(query, max_results=max_results)
            if not results:
                return "(no recent relevant results found)"
            return "\n".join([f"• {r['body']}" for r in results if r.get('body')])
    except Exception as e:
        return f"(search error: {str(e)})"


def get_weather(destination: str = "srinagar", days=7) -> str:
    lat, lon = geocode_destination(destination)
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,apparent_temperature,weathercode,windspeed_10m,precipitation"
        f"&daily=weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum"
        f"&timezone=Asia/Kolkata"
        f"&forecast_days={days}"
    )
    try:
        r = requests.get(url, timeout=12)
        r.raise_for_status()
        data = r.json()

        current = data["current"]
        daily = data["daily"]

        lines = []
        lines.append(
            f"**Right now**: Temp {current['temperature_2m']}°C (feels {current['apparent_temperature']}°C), "
            f"Wind {current['windspeed_10m']} km/h, Precip {current['precipitation']} mm"
        )
        lines.append("**7-day forecast**:")

        for i in range(len(daily["time"])):
            date = daily["time"][i].split("T")[0]
            t_max = daily["temperature_2m_max"][i]
            t_min = daily["temperature_2m_min"][i]
            precip = daily["precipitation_sum"][i]
            snow = daily["snowfall_sum"][i]
            wcode = daily["weathercode"][i]

            emoji = "❄️" if snow > 0 else "🌧️" if precip > 0 else "☀️"
            lines.append(
                f"{date}: {emoji} {t_min}°C – {t_max}°C, Precip {precip} mm, Snow {snow} cm (code {wcode})"
            )

        return "\n".join(lines)

    except Exception as e:
        return f"Weather data unavailable — {str(e)}"


# ────────────────────────────────────────────────
# Researcher
# ────────────────────────────────────────────────

def researcher(state: TravelState) -> dict:
    print("\n[RESEARCH] →", state["destination"])

    dest = state["destination"].strip()

    with ThreadPoolExecutor(max_workers=2) as executor:
        search_task = executor.submit(
            web_search,
            f"{dest} winter travel conditions weather road access safety tourist challenges {state['start_date']} to {state['end_date']}"
        )
        weather_task = executor.submit(get_weather, dest)

    search_content = search_task.result()
    weather_str   = weather_task.result()

    prompt = f"""You are a cautious, factual winter travel researcher.

Use ONLY the provided data. No external knowledge. No optimism.

WEB RESULTS:
{search_content}

WEATHER DATA:
{weather_str}

Create concise bullet-point research ONLY covering:

• Current & typical winter weather (Dec–Feb): temp range, snow, wind, extremes
• Road status & access (highways, popular spots like Gulmarg/Sonamarg if relevant)
• Main tourist difficulties right now (transport, crowds, weather impact)
• Serious safety risks (avalanches, roads, cold, stranding)

Be brutally honest. Use facts only. Max 300 words. Output only bullets, no intro text."""

    try:
        resp = llm.invoke(prompt)
        research_text = resp.content.strip()
    except Exception as e:
        research_text = f"Research failed: {str(e)}"

    return {
        "research": research_text,
        "weather_snapshot": weather_str
    }


# ────────────────────────────────────────────────
# Formatter
# ────────────────────────────────────────────────

def formatter(state: TravelState) -> dict:
    print("\n[FORMAT] → generating user-facing HTML")

    prompt = f"""Output ONLY the HTML code below.  
NOTHING before <div class="winter-guide">  
NOTHING after </div>  
No explanations, no thinking, no markdown, no comments, no extra words.

Replace every <!-- fill --> with real, short bullet points from the research.

Research:
{state['research']}

Weather:
{state['weather_snapshot']}

Dates: {state['start_date']} – {state['end_date']}

<div class="winter-guide">
  <h2>❄️ Winter Journey to {state['destination']}</h2>
  
  <p class="period">Planning period: {state['start_date']} – {state['end_date']}</p>

  <div class="card weather">
    <h3>🌡️ Weather Snapshot</h3>
    <pre style="white-space: pre-wrap; font-family: inherit; background: rgba(0,0,0,0.2); padding: 12px; border-radius: 8px;">{state['weather_snapshot']}</pre>
  </div>

  <div class="card">
    <h3>Weather Patterns (Dec–Feb)</h3>
    <ul class="content-list">
      <!-- fill real bullets from research here -->
    </ul>
  </div>

  <div class="card warning">
    <h3>🛣️ Roads & Access</h3>
    <ul class="content-list">
      <!-- fill real bullets from research here -->
    </ul>
  </div>

  <div class="card">
    <h3>🎒 Tourist Challenges</h3>
    <ul class="content-list">
      <!-- fill real bullets from research here -->
    </ul>
  </div>

  <div class="card">
    <h3>⚠️ Safety Notes</h3>
    <ul class="content-list">
      <!-- fill real bullets from research here -->
    </ul>
  </div>

  <div class="card verdict">
    <h3>Should you travel now?</h3>
    <p class="verdict-text"><strong>Yes / Conditional / Not recommended</strong></p>
    <p class="alternatives"><!-- fill alternatives --></p>
  </div>
</div>"""

    try:
        resp = llm.invoke(prompt)
        html = resp.content.strip()

        # Light wrapper if needed
        if not html.startswith('<div class="winter-guide">'):
            html = '<div class="winter-guide">' + html
        if not html.endswith('</div>'):
            html += '</div>'

        print("[FORMAT OK] Length:", len(html))

    except Exception as e:
        print(f"[FORMAT ERROR] {str(e)}")
        html = (
            '<div class="winter-guide">'
            '  <div class="card error">'
            '    <h3>⚠️ Guide Issue</h3>'
            '    <p>Formatting failed — raw research and weather are above.</p>'
            '    <p>Try again or different destination.</p>'
            '  </div>'
            '</div>'
        )

    return {"formatted_output": html}


# ────────────────────────────────────────────────
# Graph
# ────────────────────────────────────────────────

workflow = StateGraph(TravelState)

workflow.add_node("researcher", researcher)
workflow.add_node("formatter", formatter)

workflow.set_entry_point("researcher")
workflow.add_edge("researcher", "formatter")
workflow.add_edge("formatter", END)

graph = workflow.compile()


# ────────────────────────────────────────────────
# Public API entry point
# ────────────────────────────────────────────────

def run_agent(destination: str, start_date: str, end_date: str) -> dict:
    initial_state: TravelState = {
        "destination": destination.strip(),
        "start_date": start_date,
        "end_date": end_date,
        "research": "",
        "weather_snapshot": "",
        "formatted_output": "",
    }

    try:
        final = graph.invoke(initial_state)

        weather_value = final.get("weather_snapshot", "Weather data unavailable")
        if not isinstance(weather_value, str):
            weather_value = str(weather_value).strip()

        guide_value = final.get("formatted_output", "<p>No guide generated.</p>")
        if not isinstance(guide_value, str):
            guide_value = str(guide_value).strip()

        return {
            "guide": guide_value,
            "weather": weather_value
        }

    except Exception as e:
        print(f"[RUN_AGENT ERROR] {str(e)}")
        return {
            "guide": (
                '<div class="winter-guide">'
                '<div class="card error">'
                '<h3>⚠️ Planning Error</h3>'
                f'<p>{str(e)}</p>'
                '<p>Please try again later.</p>'
                '</div>'
                '</div>'
            ),
            "weather": "Weather unavailable due to error"
        }