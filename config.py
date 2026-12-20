"""Central configuration for Fasal Dost AI.

Secrets are read ONLY through get_secret() (Streamlit Cloud st.secrets).
No dotenv, no os.getenv.
"""

import streamlit as st


def get_secret(name: str) -> str:
    try:
        return str(st.secrets.get(name, "")).strip()
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Secret names (placeholders only; values live in Streamlit Cloud secrets)
# ---------------------------------------------------------------------------
SECRET_ROBOFLOW = "ROBOFLOW_API_KEY"
SECRET_OPENROUTER = "OPENROUTER_API_KEY"
SECRET_GROQ = "GROQ_API_KEY"

# ---------------------------------------------------------------------------
# Timeouts / thresholds
# ---------------------------------------------------------------------------
VISION_TIMEOUT = 7          # seconds, per single model attempt
TREATMENT_TIMEOUT = 7       # seconds, per single model attempt
WEATHER_TIMEOUT = 5         # seconds
WEATHER_CACHE_TTL = 1800    # seconds (30 min)

CONFIDENCE_THRESHOLD = 60   # percent; below this -> ask for a clearer photo
ROBOFLOW_MIN_CONFIDENCE = 0.4

RAIN_PROB_THRESHOLD = 50    # percent
RAIN_MM_THRESHOLD = 2.0     # mm

DEFAULT_COOLDOWN_SECONDS = 60  # used on HTTP 429 when Retry-After is missing

# ---------------------------------------------------------------------------
# Image settings
# ---------------------------------------------------------------------------
IMAGE_MAX_SIZE = (640, 640)
IMAGE_JPEG_QUALITY = 80

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
ROBOFLOW_URL_TEMPLATE = "https://serverless.roboflow.com/{model_id}"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_TIMEZONE = "Asia/Karachi"

# ---------------------------------------------------------------------------
# Supported crops / demo ids
# ---------------------------------------------------------------------------
CROPS = ["Wheat", "Tomato"]
LANGUAGES = ["English", "Roman Urdu"]
DEMO_CASE_IDS = ["wheat_yellow_rust", "tomato_early_blight", "healthy_leaf"]

# ---------------------------------------------------------------------------
# Vision failover (sequential, ONE model at a time)
# provider: "roboflow" | "openrouter"
# ---------------------------------------------------------------------------
ROBOFLOW_MODELS = {
    "Wheat": [
        {
            "provider": "roboflow",
            "model_id": "wheat-leaf-disease-detection/3",
            "labels": ["healthy", "rust", "septoria"],
        },
        {
            "provider": "roboflow",
            "model_id": "wheat-plant-diseases-tymqc/6",
            "labels": ["healthy", "barley yellow dwarf", "leaf rust", "pwdery mildew"],
        },
    ],
    "Tomato": [
        {
            "provider": "roboflow",
            "model_id": "plant-diseases-detection-weh7m/4",
            "labels": [
                "Tomato Bacterial Spot",
                "Tomato Early Blight",
                "Tomato Healthy",
                "Tomato Leaf Mold",
            ],
        },
    ],
}

GROQ_VISION_MODEL = "qwen/qwen3.8-27b"

OPENROUTER_VISION_MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
]

# Allowed disease keys per crop (used to constrain the OpenRouter vision prompt)
DISEASE_KEYS_BY_CROP = {
    "Wheat": [
        "wheat_rust",
        "wheat_septoria",
        "wheat_barley_yellow_dwarf",
        "wheat_powdery_mildew",
        "wheat_healthy",
    ],
    "Tomato": [
        "tomato_early_blight",
        "tomato_bacterial_spot",
        "tomato_leaf_mold",
        "tomato_healthy",
    ],
}

# ---------------------------------------------------------------------------
# Treatment / Roman Urdu failover (sequential, ONE model at a time)
# ---------------------------------------------------------------------------
TREATMENT_MODELS = [
    {
        "provider": "groq",
        "model": "openai/gpt-oss-20b",
        "extra": {
            "reasoning_effort": "low",
            "include_reasoning": False,   # never combine with reasoning_format
            "max_completion_tokens": 450,
            "temperature": 0.2,
        },
    },
    {
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "extra": {
            "reasoning_effort": "low",
            "include_reasoning": False,
            "max_completion_tokens": 450,
            "temperature": 0.2,
        },
    },
    {
        "provider": "groq",
        "model": "qwen/qwen3.8-27b",
        "extra": {
            "reasoning_effort": "none",
            "max_completion_tokens": 350,
            "temperature": 0.2,
        },
    },
    {
        "provider": "openrouter",
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "extra": {"max_tokens": 450, "temperature": 0.2},
    },
    {
        "provider": "openrouter",
        "model": "nvidia/nemotron-3.5-lightning:free",
        "extra": {"max_tokens": 450, "temperature": 0.2},
    },
]

DEPRECATED_MODELS = {
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    "qwen/qwen3.6-27b",
    "groq/compound",
}


def is_model_allowed(model_name: str) -> bool:
    """Guard: never call a deprecated model."""
    return model_name not in DEPRECATED_MODELS


# ---------------------------------------------------------------------------
# Label normalization (raw model label -> internal disease_key)
# NOTE: "pwdery mildew" is an intentional exact typo from the Roboflow model.
# ---------------------------------------------------------------------------
LABEL_NORMALIZATION = {
    # Wheat
    "rust": "wheat_rust",
    "leaf rust": "wheat_rust",
    "yellow rust": "wheat_rust",
    "stripe rust": "wheat_rust",
    "septoria": "wheat_septoria",
    "barley yellow dwarf": "wheat_barley_yellow_dwarf",
    "pwdery mildew": "wheat_powdery_mildew",
    "powdery mildew": "wheat_powdery_mildew",
    # Tomato
    "tomato bacterial spot": "tomato_bacterial_spot",
    "tomato early blight": "tomato_early_blight",
    "tomato leaf mold": "tomato_leaf_mold",
    "tomato healthy": "tomato_healthy",
}


def normalize_label(raw_label: str, crop: str) -> str:
    """Map a raw model label to an internal disease_key.

    Plain "healthy" is resolved by crop. Unknown labels -> "unknown_disease".
    Already-normalized keys (e.g. "wheat_rust") pass through if known.
    """
    label = str(raw_label or "").strip().lower().replace("_", " ")
    if not label:
        return "unknown_disease"
    if label in LABEL_NORMALIZATION:
        return LABEL_NORMALIZATION[label]
    if "healthy" in label:
        return f"{str(crop).strip().lower()}_healthy"
    as_key = label.replace(" ", "_")
    for keys in DISEASE_KEYS_BY_CROP.values():
        if as_key in keys:
            return as_key
    return "unknown_disease"


def is_healthy_key(disease_key: str) -> bool:
    return str(disease_key).endswith("_healthy")


# ---------------------------------------------------------------------------
# Disclaimers (must contain the required label sentence)
# ---------------------------------------------------------------------------
REQUIRED_LABEL_SENTENCE_EN = "Follow the product label and confirm with a local agriculture officer."
DEFAULT_DISCLAIMER_EN = (
    "AI-assisted guidance only, not a lab diagnosis. "
    "Follow the product label and confirm with a local agriculture officer."
)
DEFAULT_DISCLAIMER_UR = (
    "Yeh sirf AI ki madad se di gayi rehnumai hai, lab tashkhees nahi. "
    "Product label par amal karein aur mukami agriculture officer se tasdeeq karein."
)

# ---------------------------------------------------------------------------
# Data files
# ---------------------------------------------------------------------------
CITIES_PATH = "data/cities.json"
TREATMENT_CARDS_PATH = "data/treatment_cards.json"
DEMO_CASES_PATH = "data/demo_cases.json"

OPEN_METEO_CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0)"
