"""Treatment agent: local cards first, optional LLM polish for ONE language.

Failover order (ONE model at a time, 7s timeout, blank keys skipped):
  Groq gpt-oss-20b -> Groq gpt-oss-120b -> Groq qwen3.8-27b
  -> OpenRouter nemotron-3-ultra -> OpenRouter nemotron-3.5-lightning
  -> local treatment_cards.json (0 LLM calls)
"""

import re
import time

import requests
import streamlit as st

from config import (
    DEFAULT_COOLDOWN_SECONDS,
    DEFAULT_DISCLAIMER_EN,
    DEFAULT_DISCLAIMER_UR,
    GROQ_URL,
    OPENROUTER_URL,
    REQUIRED_LABEL_SENTENCE_EN,
    SECRET_GROQ,
    SECRET_OPENROUTER,
    TREATMENT_CARDS_PATH,
    TREATMENT_MODELS,
    TREATMENT_TIMEOUT,
    get_secret,
    is_model_allowed,
)
from utils.json_utils import extract_json, load_json_file

REQUIRED_LABEL_SENTENCE_UR = (
    "Product label par amal karein aur mukami agriculture officer se tasdeeq karein."
)

_FALLBACK_CARD = {
    "disease_name_en": "Unrecognized Problem",
    "disease_name_ur": "Na-maloom Masla",
    "symptoms_en": ["Symptoms could not be matched to a known disease"],
    "severity_default": "Unknown",
    "steps_en": [
        "Take a clearer, close-up photo of one affected leaf in daylight.",
        "Show the affected plants to a local agriculture officer.",
        "Do not spray anything until the problem is confirmed.",
    ],
    "steps_ur": [
        "Din ki roshni mein ek mutasir patte ki saaf, qareeb se tasveer lein.",
        "Mutasir paudhe mukami agriculture officer ko dikhayein.",
        "Masla confirm hone tak koi spray na karein.",
    ],
    "spray_advice_en": "No spray recommended until the problem is confirmed. "
    + REQUIRED_LABEL_SENTENCE_EN,
    "spray_advice_ur": "Masla confirm hone tak spray na karein. " + REQUIRED_LABEL_SENTENCE_UR,
    "cost_range_pkr": "Cost cannot be estimated until the problem is confirmed",
    "disclaimer_en": DEFAULT_DISCLAIMER_EN,
    "disclaimer_ur": DEFAULT_DISCLAIMER_UR,
}

# Reject LLM text that contains numeric dosages (we never invent dosages).
_DOSAGE_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:ml|mls|ltr|litres?|liters?|gms?|grams?|kg|cc|tbsp|tsp|l|g)\b"
    r"|\d+(?:[.,]\d+)?\s*%",
    re.IGNORECASE,
)
_DELAY_WORDS = (
    "delay", "postpone", "wait", "hold", "mulatvi", "mulavi", "ruk", "baad", "intezar",
)


class _LLMError(Exception):
    """One LLM attempt failed (message is safe to log)."""


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _load_cards() -> dict:
    cards = load_json_file(TREATMENT_CARDS_PATH, {})
    return cards if isinstance(cards, dict) else {}


def get_card(disease_key: str) -> dict:
    """Return the treatment card for disease_key (falls back to unknown_disease)."""
    cards = _load_cards()
    card = cards.get(disease_key) or cards.get("unknown_disease") or _FALLBACK_CARD
    return card


# ---------------------------------------------------------------------------
# Cooldown (HTTP 429) tracking in session_state, per model
# ---------------------------------------------------------------------------
def _cooldown_map(provider: str) -> dict:
    key = f"{provider}_cooldown_until"
    current = st.session_state.get(key)
    if not isinstance(current, dict):
        current = {}
        st.session_state[key] = current
    return current


def _retry_after_seconds(response) -> int:
    try:
        value = float(response.headers.get("Retry-After", ""))
    except Exception:
        value = float(DEFAULT_COOLDOWN_SECONDS)
    return max(1, min(int(value), 600))


# ---------------------------------------------------------------------------
# Prompt + validation
# ---------------------------------------------------------------------------
def _build_messages(card: dict, disease_key: str, lang: str, rain_tomorrow: bool,
                    weather_unavailable: bool, base_steps: list, base_spray: str) -> list:
    if lang == "ur":
        language_name = "Roman Urdu (Urdu written in English/Latin letters, NOT Urdu script)"
        required_sentence = REQUIRED_LABEL_SENTENCE_UR
    else:
        language_name = "simple English"
        required_sentence = REQUIRED_LABEL_SENTENCE_EN

    if weather_unavailable:
        weather_line = "Weather is unavailable: advise avoiding spray before rain."
    elif rain_tomorrow:
        weather_line = "Rain is likely tomorrow: the spray advice MUST say to delay spraying."
    else:
        weather_line = "No significant rain tomorrow: suggest cool morning or evening spraying."

    system = (
        "You are a careful crop advisor for small farmers in Pakistan. "
        "Rewrite the given advice in short, simple words. Never invent pesticide brand names. "
        "Never give numeric doses, quantities, or concentrations. "
        "Reply with ONLY a JSON object and no other text."
    )
    user = (
        f"Disease: {card.get('disease_name_en', disease_key)}\n"
        f"Language: {language_name}\n"
        f"{weather_line}\n"
        f"Base steps: {base_steps}\n"
        f"Base spray advice: {base_spray}\n\n"
        "Task: rewrite as 3 or 4 short action steps (max 25 words each) and one short spray "
        "advice sentence. The spray advice must end with this exact sentence: "
        f'"{required_sentence}"\n'
        'Output format: {"steps": ["...", "..."], "spray_advice": "..."}'
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _validate_llm_output(parsed, lang: str, rain_tomorrow: bool):
    """Return (steps, spray) if the LLM output is safe and well-formed, else None."""
    if not isinstance(parsed, dict):
        return None

    steps = parsed.get("steps")
    spray = parsed.get("spray_advice")
    if not isinstance(steps, list) or not isinstance(spray, str):
        return None

    clean_steps = []
    for item in steps:
        if not isinstance(item, str):
            return None
        text = item.strip()
        if text:
            clean_steps.append(text[:300])
    spray = spray.strip()[:500]

    if not (2 <= len(clean_steps) <= 6) or not spray:
        return None

    if _DOSAGE_RE.search(" ".join(clean_steps) + " " + spray):
        return None

    if rain_tomorrow and not any(word in spray.lower() for word in _DELAY_WORDS):
        return None

    required = REQUIRED_LABEL_SENTENCE_UR if lang == "ur" else REQUIRED_LABEL_SENTENCE_EN
    if required.lower() not in spray.lower():
        if not spray.endswith((".", "!", "?")):
            spray += "."
        spray = f"{spray} {required}"

    return clean_steps, spray


# ---------------------------------------------------------------------------
# One LLM attempt
# ---------------------------------------------------------------------------
def _call_llm(attempt: dict, api_key: str, messages: list) -> str:
    provider = attempt["provider"]
    model = attempt["model"]
    if not is_model_allowed(model):
        raise _LLMError("model is deprecated, skipped")

    url = GROQ_URL if provider == "groq" else OPENROUTER_URL
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {"model": model, "messages": messages}
    payload.update(attempt.get("extra", {}))

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=TREATMENT_TIMEOUT)
    except requests.exceptions.Timeout:
        raise _LLMError(f"timeout after {TREATMENT_TIMEOUT}s")
    except requests.exceptions.ConnectionError:
        raise _LLMError("connection error")
    except Exception as exc:
        raise _LLMError(type(exc).__name__)

    if response.status_code == 429:
        seconds = _retry_after_seconds(response)
        _cooldown_map(provider)[model] = time.time() + seconds
        raise _LLMError(f"HTTP 429 rate limited, cooling down {seconds}s")
    if response.status_code != 200:
        raise _LLMError(f"HTTP {response.status_code}")

    try:
        content = response.json()["choices"][0]["message"].get("content") or ""
    except Exception:
        raise _LLMError("unexpected response shape")

    if not content.strip():
        raise _LLMError("empty response")
    return content


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def get_treatment(vision: dict, weather: dict, language: str, use_llm_polish: bool) -> dict:
    """Build treatment fields for both languages.

    vision : dict with disease_key, is_healthy, needs_clearer_photo, api_failed
    weather: dict from weather_agent.get_weather_advice() or {} / None when skipped
    language: "English" | "Roman Urdu"  (only this language is LLM-polished)

    Returns: steps_en, steps_ur, spray_advice_en, spray_advice_ur, cost_range_pkr,
    disclaimer_en, disclaimer_ur, treatment_provider, failover_log (list[str]),
    calls ({roboflow_calls, openrouter_calls, groq_calls}), cache_hit (bool).
    """
    weather = weather or {}
    disease_key = str(vision.get("disease_key") or "unknown_disease")
    is_healthy = bool(vision.get("is_healthy"))
    needs_clearer_photo = bool(vision.get("needs_clearer_photo"))
    api_failed = bool(vision.get("api_failed"))
    lang = "ur" if language == "Roman Urdu" else "en"

    # Safety gates: unclear / failed / unknown -> use the "unknown" card (no spray).
    use_unknown_card = needs_clearer_photo or api_failed
    card = get_card("unknown_disease") if use_unknown_card else get_card(disease_key)

    skip_text_llm = (
        is_healthy
        or needs_clearer_photo
        or api_failed
        or disease_key == "unknown_disease"
    )
    use_card_spray = skip_text_llm or not card.get("spray_eligible", True)

    spray_en = card.get("spray_advice_en", "")
    spray_ur = card.get("spray_advice_ur", "")
    if not use_card_spray:
        spray_en = weather.get("spray_advice_en") or spray_en
        spray_ur = weather.get("spray_advice_ur") or spray_ur
        spray_en = "Confirm treatment with a local agriculture officer first. " + spray_en
        spray_ur = "Pehle agriculture officer se ilaaj ki tasdeeq karein. " + spray_ur

    out = {
        "steps_en": list(card.get("steps_en", [])),
        "steps_ur": list(card.get("steps_ur", [])),
        "spray_advice_en": spray_en,
        "spray_advice_ur": spray_ur,
        "cost_range_pkr": card.get("cost_range_pkr", ""),
        "cost_source": card.get("cost_source", ""),
        "disclaimer_en": card.get("disclaimer_en", DEFAULT_DISCLAIMER_EN),
        "disclaimer_ur": card.get("disclaimer_ur", DEFAULT_DISCLAIMER_UR),
        "treatment_provider": "Local treatment_cards.json",
        "failover_log": [],
        "calls": {"roboflow_calls": 0, "openrouter_calls": 0, "groq_calls": 0},
        "cache_hit": False,
    }
    log = out["failover_log"]

    if skip_text_llm:
        log.append("Text LLMs skipped (healthy, unclear photo, failed, or unknown): local cards used.")
        return out
    if not use_llm_polish:
        log.append("LLM polish is off: local treatment_cards.json used.")
        return out

    rain_tomorrow = bool(weather.get("rain_tomorrow", False))
    weather_unavailable = bool(weather.get("weather_unavailable", False))

    # 1) Session cache (protects free-tier caps)
    cache_key = (disease_key, rain_tomorrow, weather_unavailable, lang)
    cache = st.session_state.get("llm_cache")
    if not isinstance(cache, dict):
        cache = {}
        st.session_state["llm_cache"] = cache

    def _apply(steps: list, spray: str) -> None:
        if lang == "ur":
            out["steps_ur"] = steps
        else:
            out["steps_en"] = steps

    cached = cache.get(cache_key)
    if isinstance(cached, dict) and cached.get("steps") and cached.get("spray"):
        _apply(list(cached["steps"]), str(cached["spray"]))
        out["treatment_provider"] = f"{cached.get('provider', 'LLM')} (cached)"
        out["cache_hit"] = True
        log.append("Treatment served from session cache: 0 LLM calls.")
        return out

    # 2) Sequential LLM failover
    base_steps = out["steps_ur"] if lang == "ur" else out["steps_en"]
    base_spray = out["spray_advice_ur"] if lang == "ur" else out["spray_advice_en"]
    messages = _build_messages(
        card, disease_key, lang, rain_tomorrow, weather_unavailable, base_steps, base_spray
    )

    for attempt in TREATMENT_MODELS:
        provider = attempt["provider"]
        model = attempt["model"]
        label = f"{'Groq' if provider == 'groq' else 'OpenRouter'} {model}"

        api_key = get_secret(SECRET_GROQ if provider == "groq" else SECRET_OPENROUTER)
        if not api_key:
            log.append(f"Skipped {label}: API key is blank.")
            continue

        until = _cooldown_map(provider).get(model, 0.0)
        remaining = int(until - time.time())
        if remaining > 0:
            log.append(f"Skipped {label}: cooling down for {remaining}s after HTTP 429.")
            continue

        out["calls"][f"{provider}_calls"] += 1
        try:
            content = _call_llm(attempt, api_key, messages)
        except _LLMError as exc:
            log.append(f"Failed {label}: {exc}. Trying next model.")
            continue
        except Exception as exc:  # defensive
            log.append(f"Failed {label}: {type(exc).__name__}. Trying next model.")
            continue

        validated = _validate_llm_output(extract_json(content), lang, rain_tomorrow)
        if validated is None:
            log.append(f"Rejected {label}: invalid or unsafe JSON output. Trying next model.")
            continue

        steps, spray = validated
        _apply(steps, spray)
        out["treatment_provider"] = label
        cache[cache_key] = {"steps": steps, "spray": spray, "provider": label}
        log.append(f"Success {label}.")
        return out

    log.append("All text LLMs failed or were skipped: local treatment_cards.json used.")
    return out
