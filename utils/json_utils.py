"""Defensive JSON helpers: fence stripping, extraction, file loading."""

import json
import re
from pathlib import Path

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)

_BASE_DIR = Path(__file__).resolve().parent.parent


def strip_markdown_fences(text: str) -> str:
    """Remove <think> blocks and ```json fences, returning the inner text."""
    if not isinstance(text, str):
        return ""
    cleaned = _THINK_RE.sub("", text).strip()
    match = _FENCE_RE.search(cleaned)
    if match:
        cleaned = match.group(1).strip()
    return cleaned


def extract_json(text: str):
    """Return the first JSON object (dict) found in text, or None.

    Handles markdown fences, <think> blocks, and prose around the JSON.
    """
    cleaned = strip_markdown_fences(text)
    if not cleaned:
        return None

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    decoder = json.JSONDecoder()
    for index, char in enumerate(cleaned):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(cleaned[index:])
        except Exception:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def load_json_file(relative_path: str, default=None):
    """Load a JSON file relative to the repo root. Returns default on any error."""
    try:
        with open(_BASE_DIR / relative_path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return default
