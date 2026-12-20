"""Vision agent: sequential failover, ONE model at a time, 7s timeout.

Groq vision first; existing crop-specific Roboflow and OpenRouter models remain fallbacks.
Blank API keys are skipped. Every skip/failure is recorded in failover_log.
"""

import math
import requests

from agents.treatment_agent import get_card
from config import (
    CONFIDENCE_THRESHOLD,
    GROQ_URL,
    GROQ_VISION_MODEL,
    SECRET_GROQ,
    DISEASE_KEYS_BY_CROP,
    OPENROUTER_URL,
    OPENROUTER_VISION_MODELS,
    ROBOFLOW_MIN_CONFIDENCE,
    ROBOFLOW_MODELS,
    ROBOFLOW_URL_TEMPLATE,
    SECRET_OPENROUTER,
    SECRET_ROBOFLOW,
    VISION_TIMEOUT,
    get_secret,
    is_healthy_key,
    is_model_allowed,
    normalize_label,
)
from utils.image_utils import image_bytes_to_base64
from utils.json_utils import extract_json


class _ModelError(Exception):
    """A single model attempt failed (message is safe to log)."""


def _new_calls() -> dict:
    return {"roboflow_calls": 0, "openrouter_calls": 0, "groq_calls": 0}


def _to_float(value) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else 0.0
    except Exception:
        return 0.0


def _to_percent(value) -> int:
    """Convert 0..1 (or already 0..100) confidence to an int 0..100."""
    number = _to_float(value)
    if number <= 1.0:
        number *= 100.0
    return max(0, min(100, int(round(number))))


def _describe_exception(exc: Exception) -> str:
    if isinstance(exc, requests.exceptions.Timeout):
        return f"timeout after {VISION_TIMEOUT}s"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "connection error"
    return type(exc).__name__


def _allowed_keys(crop: str) -> list:
    return DISEASE_KEYS_BY_CROP.get(crop, [])


def _constrain_key(disease_key: str, crop: str) -> str:
    """Keep only keys that belong to the selected crop."""
    if disease_key in _allowed_keys(crop):
        return disease_key
    return "unknown_disease"


# ---------------------------------------------------------------------------
# Roboflow
# ---------------------------------------------------------------------------
def _parse_roboflow(data: dict):
    """Return (raw_label, confidence_percent) or None. Supports predictions[] and top."""
    best_label = None
    best_conf = -1.0

    predictions = data.get("predictions")
    if isinstance(predictions, list):
        for item in predictions:
            if not isinstance(item, dict):
                continue
            label = item.get("class") or item.get("class_name")
            conf = _to_float(item.get("confidence"))
            if label and conf > best_conf:
                best_label, best_conf = str(label), conf
    elif isinstance(predictions, dict):
        for label, value in predictions.items():
            conf = _to_float(value.get("confidence") if isinstance(value, dict) else value)
            if conf > best_conf:
                best_label, best_conf = str(label), conf

    if best_label is None and data.get("top"):
        best_label = str(data.get("top"))
        best_conf = _to_float(data.get("confidence"))

    if best_label is None:
        return None
    return best_label, _to_percent(best_conf)


def _call_roboflow(model_id: str, image_b64: str, api_key: str, crop: str):
    url = ROBOFLOW_URL_TEMPLATE.format(model_id=model_id)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    params = {"confidence": ROBOFLOW_MIN_CONFIDENCE, "format": "json"}
    try:
        response = requests.post(
            url,
            headers=headers,
            params=params,
            data=image_b64,
            timeout=VISION_TIMEOUT,
        )
    except Exception as exc:
        raise _ModelError(_describe_exception(exc))

    if response.status_code != 200:
        raise _ModelError(f"HTTP {response.status_code}")

    try:
        data = response.json()
    except Exception:
        raise _ModelError("invalid JSON response")

    parsed = _parse_roboflow(data if isinstance(data, dict) else {})
    if parsed is None:
        raise _ModelError("no prediction returned")

    raw_label, confidence = parsed
    disease_key = _constrain_key(normalize_label(raw_label, crop), crop)
    return disease_key, confidence


# ---------------------------------------------------------------------------
# OpenRouter (open-weight vision fallback)
# ---------------------------------------------------------------------------
def _vision_prompt(crop: str) -> str:
    keys = _allowed_keys(crop) + ["unknown_disease"]
    return (
        f"You are a plant pathology assistant. The image should show a {crop} leaf or plant. "
        "Classify the visible condition. "
        f"Allowed disease_key values: {', '.join(keys)}. "
        "Use unknown_disease if the image is not a clear leaf or you are unsure. "
        "Respond with ONLY a JSON object, no markdown, no extra text, in exactly this form: "
        '{"disease_key": "<one allowed value>", "confidence": <integer 0-100>}'
    )


def _call_openrouter_vision(model: str, image_b64: str, api_key: str, crop: str, *, provider="openrouter"):
    if not is_model_allowed(model):
        raise _ModelError("model is deprecated, skipped")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _vision_prompt(crop)},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 300,
    }
    endpoint = GROQ_URL if provider == "groq" else OPENROUTER_URL
    if provider == "groq":
        payload.pop("max_tokens")
        payload.update(max_completion_tokens=350, reasoning_effort="none")
    try:
        response = requests.post(
            endpoint, headers=headers, json=payload, timeout=VISION_TIMEOUT
        )
    except Exception as exc:
        raise _ModelError(_describe_exception(exc))

    if response.status_code != 200:
        raise _ModelError(f"HTTP {response.status_code}")

    try:
        content = response.json()["choices"][0]["message"].get("content") or ""
    except Exception:
        raise _ModelError("unexpected response shape")

    parsed = extract_json(content)
    if not parsed:
        raise _ModelError("model did not return valid JSON")

    raw_key = parsed.get("disease_key", "")
    disease_key = _constrain_key(normalize_label(raw_key, crop), crop)
    confidence = max(0, min(100, int(round(_to_float(parsed.get("confidence", 0))))))
    return disease_key, confidence


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def _build_result(
    crop: str,
    disease_key: str,
    confidence: int,
    api_failed: bool,
    error_message: str,
    provider: str,
    failover_log: list,
    calls: dict,
) -> dict:
    card = get_card(disease_key)
    needs_clearer_photo = (not api_failed) and (confidence < CONFIDENCE_THRESHOLD or disease_key == "unknown_disease")
    # A low-confidence "healthy" is NOT reported as healthy: ask for a clearer photo instead.
    is_healthy = (not api_failed) and (not needs_clearer_photo) and is_healthy_key(disease_key)

    return {
        "disease_key": disease_key,
        "disease_name": card.get("disease_name_en", "Unrecognized Problem"),
        "confidence": int(confidence),
        "severity": "None" if is_healthy else "Not assessed",
        "visible_symptoms": list(card.get("symptoms_en", [])),
        "is_healthy": is_healthy,
        "needs_clearer_photo": needs_clearer_photo,
        "api_failed": api_failed,
        "error_message": error_message,
        "vision_provider": provider,
        "failover_log": failover_log,
        "calls": calls,
        "crop": crop,
    }


def analyze_image(image_bytes: bytes, crop: str) -> dict:
    """Run the vision failover chain for the given crop.

    Returns a dict with: crop, disease_key, disease_name, confidence, severity,
    visible_symptoms, is_healthy, needs_clearer_photo, api_failed, error_message,
    vision_provider, failover_log (list[str]), calls
    ({roboflow_calls, openrouter_calls, groq_calls}).
    """
    failover_log: list = []
    calls = _new_calls()

    image_b64, image_error = image_bytes_to_base64(image_bytes)
    if image_error:
        failover_log.append(f"Image preparation failed: {image_error}")
        return _build_result(
            crop, "unknown_disease", 0, True, image_error,
            "None (image could not be read)", failover_log, calls,
        )

    # Build ordered attempt list: Roboflow models for the crop, then OpenRouter models.
    attempts = [("groq", get_secret("GROQ_VISION_MODEL") or GROQ_VISION_MODEL)]
    for model in ROBOFLOW_MODELS.get(crop, []):
        attempts.append(("roboflow", model["model_id"]))
    for model_name in OPENROUTER_VISION_MODELS:
        attempts.append(("openrouter", model_name))

    for provider, model_name in attempts:
        label = f"{ {'roboflow':'Roboflow','openrouter':'OpenRouter','groq':'Groq'}[provider]} {model_name}"
        api_key = get_secret({"roboflow": SECRET_ROBOFLOW, "openrouter": SECRET_OPENROUTER, "groq": SECRET_GROQ}[provider])

        if not api_key:
            failover_log.append(f"Skipped {label}: API key is blank.")
            continue

        calls[f"{provider}_calls"] += 1
        try:
            if provider == "roboflow":
                disease_key, confidence = _call_roboflow(model_name, image_b64, api_key, crop)
            else:
                disease_key, confidence = _call_openrouter_vision(
                    model_name, image_b64, api_key, crop, provider=provider
                )
        except _ModelError as exc:
            failover_log.append(f"Failed {label}: {exc}. Trying next model.")
            continue
        except Exception as exc:  # defensive: never crash the app
            failover_log.append(f"Failed {label}: {type(exc).__name__}. Trying next model.")
            continue

        failover_log.append(f"Success {label}: model score {confidence}/100.")
        return _build_result(
            crop, disease_key, confidence, False, "", label, failover_log, calls
        )

    message = (
        "Could not analyze the photo right now. All vision models failed or no API keys "
        "are set. Please try again later or use Demo Mode."
    )
    failover_log.append("All vision models failed or were skipped.")
    return _build_result(
        crop, "unknown_disease", 0, True, message,
        "None (all vision models failed)", failover_log, calls,
    )
