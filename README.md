# Fasal Dost AI 🌾

A mobile-first agricultural advisory assistant for Pakistani wheat and tomato farmers. Upload a leaf photo, choose the crop and farm coordinates, and get a possible diagnosis, a tomorrow-rain check, and practical English or Roman Urdu guidance.

## Run locally

Use Python 3.11 or 3.12. From the repository root:

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell (instead of the command above): .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

Open the URL printed by Streamlit (normally `http://localhost:8501`). Demo mode needs no API keys. Use the top-right **⋮ menu → System / Light / Dark**. This is Streamlit's actual theme selector: native widgets and the responsive report use the same theme, and the browser remembers the selection across reloads. No fake theme toggle or JavaScript theme hack.

### Local and Streamlit Cloud secrets

Create `.streamlit/secrets.toml` locally (ignored by Git), or enter the values in Streamlit Community Cloud's **Settings → Secrets**. Only enable providers you have credentials for. The example values below are empty on purpose.

```toml
GROQ_API_KEY = ""
ROBOFLOW_API_KEY = ""
OPENROUTER_API_KEY = ""
# Optional: override the default Groq vision model with a verified image-capable model.
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
```

Never paste real keys into Git, logs, issues, screenshots, or source code. Leaf images submitted for live analysis are sent to configured vision providers; the chosen coordinates are sent to Open-Meteo for weather. Demo leaves are synthetic result fixtures only; no image or API request is sent in demo mode.

## User workflow

1. Choose **Live photo** or one of three prepared demos (wheat rust, tomato early blight, healthy wheat leaf).
2. For live mode, upload a clear still JPG/PNG/WEBP (12 MB, at least 128 px per side, at most 25 megapixels), choose Wheat or Tomato and select a predefined city or enter farm/village coordinates. The approximate coordinate range is validated; boundaries are not geocoded.
3. Select English or Roman Urdu and optionally disable AI wording refinement under Advanced options.
4. Analyze. The Vision, Weather and Treatment agents show real processing, completion, skipped and fallback states. The report identifies the analyzed crop and location and is invalidated when inputs change.
5. Review the likely condition, model-reported score, available weather, steps, prevention, spray guidance and cost only if documented. Download a plain-text summary. Provider details and call counts appear in a collapsed technical panel.

## Architecture

`main.py` orchestrates Python + Streamlit. `ui/` handles layout, visual design, report and progress. `agents/` implements the three original agents. `utils/` handles defensive image and JSON processing. `config.py` retains supported label mappings, model selection, timeouts and safety thresholds. `data/` contains city shortcuts, bilingual conservative guidance and clearly illustrative offline demo fixtures.

### Sequential failover

| Agent | Order |
|---|---|
| Vision | Groq `qwen/qwen3.8-27b` first → configured crop-specific Roboflow models → configured OpenRouter vision models. One provider/model at a time. |
| Weather | Open-Meteo (5-second timeout, cached 30 minutes) → unavailable status and conservative advice. |
| Treatment | Local bilingual guidance cards → optional Groq text refinement → configured OpenRouter text fallbacks → original local cards. |

Existing model IDs and timeouts remain in `config.py`; provider availability is not guaranteed and should be tested with actual keys. The native Streamlit theme config is in `.streamlit/config.toml`. `ui/styles.py` uses scoped CSS, native theme foreground inheritance and labelled status colors.

### Trust and limitations

- The app covers the repository's existing five wheat classes (rust, Septoria, barley yellow dwarf, powdery mildew, healthy) and four tomato classes (early blight, bacterial spot, leaf mold, healthy), plus unknown. This is not a comprehensive global disease classifier.
- A model-reported score is **not** calibrated diagnostic accuracy. Below 60, unknown, or failed vision results receive no treatment or spray recommendation. A healthy assessment skips weather and text LLM calls; the local monitoring advice remains available.
- Live severity is not measured by this pipeline; the UI shows **not assessed** rather than fabricating field severity. Demo categories, scores and rain values are illustrative, not measured results.
- Rain guidance is conditional on confirmed treatment, and missing forecasts are never interpreted as zero rain. Weather timing remains deterministic even when the optional LLM rewrites action wording.
- The team added guidance cards and demo fixtures during the redesign; the final version preserves those entries, adds bilingual symptom/prevention labels, and fixes the invalid demo JSON wrapper. General extension background references are in `data/treatment_cards.json`. These are not locally approved pesticide treatment plans. Obtain review from an agriculture officer in Pakistan before real-farm deployment. The team’s existing PKR estimates are retained in JSON for review, but hidden in the UI unless a reliable dated `cost_source` is provided.
- The native theme preference persists in browser settings. Refresh may clear the current analysis and input session; no account or farmer history is implemented.

## Quality assurance

```bash
python -m compileall -q .
python -m unittest discover -s tests -p 'test_app.py' -v
```

Optional real-browser checks (development-only dependency):

```bash
python -m pip install playwright
python -m playwright install chromium
# Terminal 1:
python -m streamlit run main.py --server.port 8502
# Terminal 2:
python tests/browser_smoke.py
```

Provide `FD_CHROMIUM` if a specific existing Chromium executable is needed. Browser test screenshots go to the ignored `artifacts/` directory. See `QA_REPORT.md` for the baseline audit, actual test results and release checklist.

## Deploy to Streamlit Community Cloud

1. Review the changes on a feature branch and open a pull request to `main`.
2. On <https://share.streamlit.io>, choose the GitHub repository, branch and **Main file path: `main.py`**.
3. Add the real secrets in Advanced settings/Secrets; deploy. Restart the app if a theme configuration edit does not take effect automatically.
4. Validate both themes, all demos, and live provider calls with test credentials before merging or deploying to a real farmer audience.

Weather data: [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). AI-assisted guidance is not a laboratory diagnosis. Always follow the product label and confirm with a local agriculture officer.
