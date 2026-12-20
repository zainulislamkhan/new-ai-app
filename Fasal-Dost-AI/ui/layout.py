"""Farmer-facing single-page controls; all interactions use native widgets."""
from __future__ import annotations

from collections.abc import Sequence
import hashlib
import streamlit as st
from config import CROPS, LANGUAGES
from utils.image_utils import validate_image

DEMO_OPTIONS = {
    "live": ("Live photo", "Apni tasveer"),
    "wheat_yellow_rust": ("Demo: Wheat rust", "Demo: Gandum zang"),
    "tomato_early_blight": ("Demo: Tomato early blight", "Demo: Tamatar early blight"),
    "healthy_leaf": ("Demo: Healthy leaf", "Demo: Sehatmand patta"),
}


def tr(language: str, en: str, ur: str) -> str:
    return ur if language == "Roman Urdu" else en


def render_header() -> str:
    left, right = st.columns([2, 1], vertical_alignment="center")
    with left:
        st.html('<div class="fd-brand"><span class="fd-mark" aria-hidden="true">🌾</span>Fasal Dost AI</div>')
    with right:
        language = st.radio("Language / Zaban", LANGUAGES, horizontal=True, key="fd_language")
    st.caption(tr(language, "Appearance: open the ⋮ menu at the top right → System / Light / Dark.",
                  "Theme: upar daen ⋮ menu se System / Light / Dark chunein."))
    st.html(f'''<section class="fd-hero" aria-label="Crop health assistant">
        <div><h1>{tr(language, 'Better crop decisions start with a leaf.', 'Behtar fasal ka faisla aik pattay se.')}</h1>
        <p>{tr(language, 'Check a wheat or tomato leaf, see local rain conditions, and get practical next steps.', 'Gandum ya tamatar ka patta check karein, maqami barish ka haal aur aglay qadam janein.')}</p></div>
        <div class="fd-glass"><strong>🌾 {tr(language,'Wheat &amp; tomato','Gandum aur tamatar')}</strong>
        <small>{tr(language,'Photo • Weather • Advice','Tasveer • Mausam • Mashwara')}</small></div>
        </section>''')
    return language


def render_controls(cities: Sequence[dict], language: str) -> dict:
    """Keep original keys; add selected city coordinates and validation state."""
    t = lambda en, ur: tr(language, en, ur)
    st.header(t("Check your crop", "Apni fasal check karein"))
    mode = st.selectbox(t("Analysis mode", "Jaanch ka tareeqa"), list(DEMO_OPTIONS),
                        format_func=lambda key: t(*DEMO_OPTIONS[key]), key="fd_mode_selector")
    demo_id = None if mode == "live" else mode
    uploaded_bytes, fingerprint, city_data = None, None, None
    crop = None
    if not demo_id:
        left, right = st.columns([1.2, 1], gap="medium")
        with left, st.container(border=True):
            st.subheader(t("Leaf photo", "Pattay ki tasveer"))
            photo = st.file_uploader(t("Upload or drag a clear photo", "Saaf tasveer upload karein"),
                type=["jpg", "jpeg", "png", "webp"], max_upload_size=12, key="fd_leaf_uploader")
            st.caption(t("JPG, PNG or WEBP • up to 12 MB • one leaf in daylight, in focus.",
                         "JPG, PNG ya WEBP • 12 MB tak • din ki roshni mein aik saaf patta."))
            if photo is not None:
                raw = photo.getvalue()
                error, preview = validate_image(raw)
                if error:
                    st.error(t(error, "Tasveer durust nahin. JPG, PNG ya WEBP mein saaf, bari tasveer upload karein."))
                else:
                    uploaded_bytes = raw
                    fingerprint = hashlib.sha256(raw).hexdigest()
                    st.image(preview, caption=t("Photo ready for analysis", "Tasveer jaanch ke liye tayyar"), width="stretch")
        with right, st.container(border=True):
            st.subheader(t("Crop & location", "Fasal aur ilaqa"))
            crop = st.radio(t("Which crop is in the photo?", "Tasveer mein kaunsi fasal hai?"), CROPS,
                format_func=lambda c: t("🌾 Wheat", "🌾 Gandum") if c == "Wheat" else t("🍅 Tomato", "🍅 Tamatar"),
                horizontal=True, key="fd_crop")
            location_mode = st.radio(t("Location method", "Ilaqa chunne ka tareeqa"), ["city", "coords"], horizontal=True,
                format_func=lambda k: t("City", "Shehar") if k == "city" else t("Coordinates", "Coordinates"), key="fd_location_mode")
            if location_mode == "city":
                names = [c["name"] for c in cities]
                city = st.selectbox(t("Nearest city", "Qareebi shehar"), names, key="fd_city")
                city_data = next((c for c in cities if c["name"] == city), None)
            else:
                st.caption(t("Enter your farm's latitude and longitude (decimal degrees).", "Khet ka latitude aur longitude decimal degrees mein dein."))
                lat = st.number_input("Latitude", min_value=-90., max_value=90., value=30.1575, format="%.5f", step=.0001, key="fd_lat")
                lon = st.number_input("Longitude", min_value=-180., max_value=180., value=71.5249, format="%.5f", step=.0001, key="fd_lon")
                # Broad geographic envelope only; no claim of precise national boundary verification.
                if 23 <= lat <= 38 and 60 <= lon <= 80:
                    name = st.text_input(t("Farm or village name (optional)", "Khet ya gaon ka naam (optional)"), max_chars=80, key="fd_place").strip()
                    city_data = {"name": name or f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}
                else:
                    st.warning(t("Enter coordinates in Pakistan's approximate geographic range.", "Pakistan ke ilaqay ke coordinates dein."))
            if city_data:
                st.caption(f"📍 {city_data['lat']:.4f}°, {city_data['lon']:.4f}°")
    else:
        st.info(t("Prepared example only — no photo upload, live weather or API calls.", "Tayyar misaal hai — live tasveer, mausam ya API call nahin."))
    # Render every run so its state remains stable through mode/language changes.
    with st.expander(t("Advanced options", "Mazeed options")):
        use_llm_polish = st.toggle(t("Refine advice wording with AI", "AI se mashwaray ke alfaaz behtar karein"), value=True, key="fd_llm_polish",
                                  help=t("Optional; diagnosis is unchanged. Local advice works without this.", "Optional; tashkhees nahin badalti. Maqami mashwara baghair is ke bhi chalta hai."))
    analyze_clicked = st.button(t("Analyze leaf" if not demo_id else "Load demo", "Patta check karein" if not demo_id else "Demo dekhein"),
        type="primary", width="stretch", key="fd_analyze_button", disabled=not (demo_id or (uploaded_bytes and crop and city_data)))
    return {"demo_case_id": demo_id, "uploaded_bytes": uploaded_bytes, "crop": crop,
            "city": city_data["name"] if city_data else None, "city_data": city_data,
            "language": language, "use_llm_polish": use_llm_polish, "analyze_clicked": analyze_clicked,
            "fingerprint": fingerprint}
