"""Weather agent: Open-Meteo forecast for tomorrow (CC BY 4.0).

Failures are never cached and never crash the app (offline fallback).
"""

import math
import requests
import streamlit as st

from config import (
    OPEN_METEO_TIMEZONE,
    OPEN_METEO_URL,
    RAIN_MM_THRESHOLD,
    RAIN_PROB_THRESHOLD,
    REQUIRED_LABEL_SENTENCE_EN,
    WEATHER_CACHE_TTL,
    WEATHER_TIMEOUT,
)

_LABEL_UR = "Product label par amal karein aur mukami agriculture officer se tasdeeq karein."


@st.cache_data(ttl=WEATHER_CACHE_TTL, show_spinner=False)
def _fetch_forecast(lat: float, lon: float) -> dict:
    """Fetch tomorrow's rain numbers. Raises on failure so errors are NOT cached."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "precipitation_probability_max,precipitation_sum",
        "timezone": OPEN_METEO_TIMEZONE,
        "forecast_days": 2,
    }
    response = requests.get(OPEN_METEO_URL, params=params, timeout=WEATHER_TIMEOUT)
    response.raise_for_status()
    daily = response.json()["daily"]
    probability = daily["precipitation_probability_max"][1]
    rain_mm = daily["precipitation_sum"][1]
    if probability is None or rain_mm is None:
        raise ValueError("Missing forecast values")
    probability, rain_mm = float(probability), float(rain_mm)
    if not (math.isfinite(probability) and math.isfinite(rain_mm) and 0 <= probability <= 100 and rain_mm >= 0):
        raise ValueError("Invalid forecast values")
    return {"rain_probability": int(round(probability)), "rain_mm": round(rain_mm, 1)}


def get_weather_advice(lat: float, lon: float) -> dict:
    """Return weather fields + spray advice for tomorrow.

    Keys: rain_tomorrow, rain_probability, rain_mm, weather_unavailable,
    spray_advice_en, spray_advice_ur.
    """
    try:
        forecast = _fetch_forecast(round(float(lat), 4), round(float(lon), 4))
    except Exception:
        return {
            "rain_tomorrow": False,
            "rain_probability": None,
            "rain_mm": None,
            "weather_unavailable": True,
            "spray_advice_en": (
                "Weather data is unavailable. Do not plan spraying from missing forecast data. "
                + REQUIRED_LABEL_SENTENCE_EN
            ),
            "spray_advice_ur": (
                "Mausam ka data dastiyab nahi. Forecast ke baghair spray ka waqt tay na karein. " + _LABEL_UR
            ),
        }

    probability = forecast["rain_probability"]
    rain_mm = forecast["rain_mm"]
    rain_tomorrow = probability >= RAIN_PROB_THRESHOLD or rain_mm >= RAIN_MM_THRESHOLD

    if rain_tomorrow:
        advice_en = (
            "Rain is likely tomorrow, so delay spraying until the leaves are dry and rain "
            "has passed. " + REQUIRED_LABEL_SENTENCE_EN
        )
        advice_ur = (
            "Kal barish ka imkan hai, is liye spray ko mulatvi karein jab tak patte sookh na "
            "jayein aur barish guzar na jaye. " + _LABEL_UR
        )
    else:
        advice_en = (
            "No significant rain expected tomorrow. If spraying is needed, spray in the cool "
            "morning or evening hours. " + REQUIRED_LABEL_SENTENCE_EN
        )
        advice_ur = (
            "Kal kisi khaas barish ki umeed nahi. Agar spray ki zaroorat ho to thandi subah "
            "ya shaam mein karein. " + _LABEL_UR
        )

    return {
        "rain_tomorrow": rain_tomorrow,
        "rain_probability": probability,
        "rain_mm": rain_mm,
        "weather_unavailable": False,
        "spray_advice_en": advice_en,
        "spray_advice_ur": advice_ur,
    }
