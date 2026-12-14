"""
LUDO — Phase 1 MVP
Weather-based coffee recommendation engine.
No LLM, no orchestration framework. Deterministic + template-based.

Flow:
    get_weather(location) -> pick_drink(weather) -> pick_message(drink, weather) -> JSON response
"""

import os
import time
import random
import requests
from dataclasses import dataclass, asdict
from typing import Optional
from dotenv import load_dotenv

load_dotenv(override=True)  # override=True: .env always wins over stale shell env vars


# ---------------------------------------------------------------------------
# 0. IP-BASED LOCATION (rough, no API key needed — good for local testing)
# ---------------------------------------------------------------------------

def get_location_from_ip() -> tuple:
    """
    Guesses the caller's approximate lat/lng from their public IP address.
    City-level accuracy only — NOT real GPS, and can be badly wrong depending
    on ISP routing. Prefer MANUAL_LAT / MANUAL_LNG in .env when accuracy matters.
    """
    try:
        resp = requests.get("http://ip-api.com/json/", timeout=3)
        resp.raise_for_status()
        data = resp.json()
        return data["lat"], data["lon"]
    except (requests.RequestException, KeyError):
        # Fallback if IP lookup fails: Bengaluru coordinates
        return 12.9716, 77.5946


def get_location() -> tuple:
    """
    Returns (lat, lng) to use for the request.
    Priority:
      1. MANUAL_LAT / MANUAL_LNG from .env, if both are set (most reliable for testing)
      2. IP-based geolocation (rough, can be inaccurate)
    """
    manual_lat = os.environ.get("MANUAL_LAT")
    manual_lng = os.environ.get("MANUAL_LNG")

    if manual_lat and manual_lng:
        return float(manual_lat), float(manual_lng)

    return get_location_from_ip()


# ---------------------------------------------------------------------------
# 1. WEATHER FETCH (with simple in-memory cache)
# ---------------------------------------------------------------------------

OPENWEATHER_API_KEY = os.environ.get("OPENWEATHER_API_KEY", "YOUR_API_KEY_HERE")
print(f"[DEBUG] API key in use (first 6 chars): {OPENWEATHER_API_KEY[:6]}...")  # TEMP
CACHE_TTL_SECONDS = 15 * 60  # 15 minutes

_weather_cache = {}  # { "lat,lng": (timestamp, weather_dict) }


def get_weather(lat: float, lng: float) -> dict:
    """
    Fetch current weather for a location. Cached per lat/lng for CACHE_TTL_SECONDS.
    Falls back to a safe default if the API fails or times out.
    """
    key = f"{round(lat, 2)},{round(lng, 2)}"
    now = time.time()

    if key in _weather_cache:
        cached_at, data = _weather_cache[key]
        if now - cached_at < CACHE_TTL_SECONDS:
            return data

    try:
        resp = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "lat": lat,
                "lon": lng,
                "appid": OPENWEATHER_API_KEY,
                "units": "metric",
            },
            timeout=3,
        )
        resp.raise_for_status()
        raw = resp.json()

        weather = {
            "temp_c": raw["main"]["temp"],
            "humidity_pct": raw["main"]["humidity"],
            "condition": raw["weather"][0]["main"],  # e.g. "Rain", "Clear", "Clouds"
            "hour": time.localtime().tm_hour,
        }
        _weather_cache[key] = (now, weather)
        return weather

    except (requests.RequestException, KeyError, IndexError) as e:
        print(f"[DEBUG] Weather API call failed: {e}")  # TEMP: remove once working
        # Fallback: safe, mild default so the app never crashes on API failure
        return {
            "temp_c": 22.0,
            "humidity_pct": 50,
            "condition": "Clear",
            "hour": time.localtime().tm_hour,
        }


# ---------------------------------------------------------------------------
# 2. DRINK METADATA
# ---------------------------------------------------------------------------

@dataclass
class Drink:
    name: str
    temp: str          # "hot" | "cold"
    caffeine: str       # "low" | "medium" | "high"
    best_for: list      # tags: "hot_weather", "cold_weather", "rain", "morning", "afternoon"


DRINK_MENU = [
    Drink("Mocha Temptation", temp="hot", caffeine="high", best_for=["cold_weather", "morning"]),
    Drink("Saffron Aurum", temp="hot", caffeine="medium", best_for=["cold_weather", "afternoon"]),
    Drink("Vanilla Harmony", temp="hot", caffeine="medium", best_for=["cold_weather", "rain", "morning"]),
    Drink("Matcha Symphony", temp="cold", caffeine="medium", best_for=["hot_weather", "afternoon"]),
    Drink("Cerulean Cloud", temp="cold", caffeine="low", best_for=["hot_weather", "afternoon"]),
    Drink("Crimson Caress", temp="cold", caffeine="low", best_for=["hot_weather", "morning"]),
    Drink("Dreamy Blossom", temp="cold", caffeine="low", best_for=["hot_weather", "morning"]),
    Drink("Astral Whisper", temp="hot", caffeine="none", best_for=["rain", "cold_weather"]),
]


# ---------------------------------------------------------------------------
# 3. DETERMINISTIC DRINK PICKER
# ---------------------------------------------------------------------------

def classify_weather(weather: dict) -> list:
    """Turn raw weather numbers into tags matching Drink.best_for."""
    tags = []

    if weather["temp_c"] >= 28 or (weather["humidity_pct"] >= 70 and weather["temp_c"] >= 25):
        tags.append("hot_weather")
    elif weather["temp_c"] < 15:
        tags.append("cold_weather")

    if weather["condition"].lower() == "rain":
        tags.append("rain")

    if 6 <= weather["hour"] < 12:
        tags.append("morning")
    elif 14 <= weather["hour"] < 17:
        tags.append("afternoon")
    elif weather["hour"] >= 21 or weather["hour"] < 5:
        tags.append("night")

    if not tags:
        tags.append("cold_weather")  # neutral/mild default leans warm+comforting

    return tags


def pick_drink(weather: dict) -> Drink:
    """Score each drink by how many weather tags it matches; return the best match."""
    tags = classify_weather(weather)

    menu = [d for d in DRINK_MENU if d.caffeine == "none"] if "night" in tags else DRINK_MENU
    scored = [
        (sum(1 for t in tags if t in drink.best_for), drink)
        for drink in menu
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[0][1]


# ---------------------------------------------------------------------------
# 4. TEMPLATED MESSAGE (no LLM)
# ---------------------------------------------------------------------------

TEMPLATES = {
    "hot_weather": [
        "It's {temp}°C out — time for a {drink} to cool down.",
        "{temp}°C and climbing. A {drink} sounds perfect right now.",
        "Hot one today. Beat the heat with a {drink}.",
    ],
    "cold_weather": [
        "It's a cool {temp}°C — a warm {drink} will hit the spot.",
        "Chilly out there. Cozy up with a {drink}.",
    ],
    "rain": [
        "Rainy day calls for a comforting {drink}.",
        "Nothing beats the rain like a warm {drink} in hand.",
    ],
    "night": [
        "It's late — a caffeine-free {drink} will help you wind down.",
    ],
    "default": [
        "Based on today's weather, a {drink} is a solid pick.",
    ],
}


def pick_message(drink: Drink, weather: dict) -> str:
    tags = classify_weather(weather)

    # Priority: rain > hot_weather > cold_weather > default
    for key in ("rain", "night", "hot_weather", "cold_weather"):
        if key in tags and key in TEMPLATES:
            template = random.choice(TEMPLATES[key])
            return template.format(temp=round(weather["temp_c"]), drink=drink.name)

    template = random.choice(TEMPLATES["default"])
    return template.format(temp=round(weather["temp_c"]), drink=drink.name)


# ---------------------------------------------------------------------------
# 5. PUBLIC ENTRY POINT
# ---------------------------------------------------------------------------

def get_recommendation(lat: float, lng: float) -> dict:
    """Main entry point: returns a JSON-serializable recommendation."""
    weather = get_weather(lat, lng)
    drink = pick_drink(weather)
    message = pick_message(drink, weather)

    return {
        "weather": weather,
        "recommendation": {
            "drink": asdict(drink),
            "message": message,
        },
    }


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    lat, lng = get_location()
    print(f"[DEBUG] Using location: lat={lat}, lng={lng}")  # TEMP: remove once confirmed

    result = get_recommendation(lat=lat, lng=lng)
    import json
    print(json.dumps(result, indent=2))