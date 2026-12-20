"""Bilingual responsive diagnosis Bento Grid; no fabricated live metrics."""
import html
import math
import streamlit as st
from agents.treatment_agent import get_card
from config import DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_UR
from ui.layout import tr


def safe(value) -> str:
    return html.escape(str(value if value is not None else ""))


def list_html(items, ordered=False):
    tag = "ol" if ordered else "ul"
    return f'<{tag}>'+''.join(f'<li>{safe(item)}</li>' for item in items or [])+f'</{tag}>'


def tile(title, body, size=""):
    return f'<section class="fd-card {size}"><h3>{safe(title)}</h3>{body}</section>'


def render_result_card(result: dict, language: str) -> None:
    t = lambda en, ur: tr(language, en, ur)
    suffix = "ur" if language == "Roman Urdu" else "en"
    card = get_card(result.get("disease_key", "unknown_disease"))
    demo = result.get("mode") == "demo"
    mode = t("Illustrative demo — not live", "Misaali demo — live nahin") if demo else t("Live photo assessment", "Live tasveer ki jaanch")
    st.subheader(t("Crop health report", "Fasal ki sehat ki report"))
    st.caption(f"{mode} • {t('Wheat','Gandum') if result.get('crop')=='Wheat' else t('Tomato','Tamatar')} • {result.get('city','')}")
    disclaimer = result.get(f"disclaimer_{suffix}") or (DEFAULT_DISCLAIMER_UR if suffix == 'ur' else DEFAULT_DISCLAIMER_EN)
    failed = result.get("api_failed")
    unknown = result.get("needs_clearer_photo") or result.get("disease_key") == "unknown_disease"
    if failed or unknown:
        if failed:
            st.error(t("Live analysis could not be completed. Try again or load a clearly labelled demo.", "Live jaanch mukammal nahin hui. Dobara koshish karein ya demo dekhein."))
        else:
            st.warning(t("No reliable diagnosis. Upload a clearer leaf photo or seek local advice. Do not spray based on this result.", "Bharosaymand tashkhees nahin. Saaf tasveer dein ya maqami mashwara lein. Is natijay par spray na karein."))
        if not failed and result.get("confidence") is not None:
            st.caption(t("Model-reported score (not calibrated): ","Model ka score (tasdeeq-shuda probability nahin): ")+f"{result['confidence']}/100")
        st.caption(disclaimer)
        return
    healthy = bool(result.get("is_healthy"))
    title = t("Crop appears healthy", "Fasal sehatmand nazar aati hai") if healthy else card.get(f"disease_name_{suffix}") or result.get("disease_name")
    try:
        score = float(result.get("confidence")); score = max(0,min(100,score)) if math.isfinite(score) else None
    except (TypeError,ValueError):
        score = None
    score_text = f"{score:.0f}/100" if score is not None else t("Not supplied", "Dastiyab nahin")
    meter = f'<div class="fd-meter" role="meter" aria-label="Model score" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{score:.0f}"><span style="width:{score:.0f}%"></span></div>' if score is not None else ''
    sev = str(result.get('severity','')).lower()
    sev = {'moderate':'medium','mild':'low'}.get(sev,sev)
    sev_map = {'low': (t('Low','Halki'),'fd-green'), 'medium':(t('Medium','Darmiyani'),'fd-amber'), 'high':(t('High','Zyada'),'fd-red'), 'none':(t('No visible issue','Wazeh masla nahin'),'fd-green')}
    severity, css = sev_map.get(sev,(t('Not assessed','Jaanch nahin hui'),''))
    severity_note = t('Illustrative demo category, not a field measurement.','Misaali demo category, khet ki paimaish nahin.') if demo else t('A single image cannot establish field-wide severity.','Aik tasveer se pooray khet ki shiddat maloom nahin hoti.')
    intro = f'<span class="fd-pill {css}">{safe(severity)}</span><div class="fd-title">{safe(title)}</div><p class="fd-note">{safe(severity_note)}</p>'
    score_body = f'<div class="fd-score">{safe(score_text)}</div>{meter}<p class="fd-note">{safe(t("Provider-reported score, not a calibrated probability of correctness.","Model ka score, tashkhees durust honay ki tasdeeq-shuda probability nahin."))}</p>'
    out = [tile(t('Possible condition & severity','Mumkinah tashkhees aur shiddat'),intro,'fd-wide'),tile(t('Model score','Model ka score'),score_body,'fd-compact')]
    symptoms = card.get(f'symptoms_{suffix}', [])
    if symptoms and not healthy:
        out.append(tile(t('Associated symptoms','Aam alamat'),list_html(symptoms)))
    if healthy:
        out.append(tile(t('Spray recommendation','Spray ka mashwara'),f'<span class="fd-pill fd-green">{safe(t("No spray recommended", "Spray ki zaroorat nahin"))}</span><p>{safe(t("Keep monitoring; a photo cannot rule out every issue.","Nigrani jari rakhein; tasveer har maslay ko rad nahin karti."))}</p>'))
    elif result.get('weather_called') and not result.get('weather_unavailable'):
        flag=bool(result.get('rain_tomorrow'))
        status = t('Rain risk — delay any advised spray','Barish ka imkaan — spray multavi karein') if flag else t('No significant rain flagged','Zyada barish flag nahin hui')
        prob=result.get('rain_probability');mm=result.get('rain_mm')
        values=f'<div class="fd-values"><div><div class="fd-value">{safe(prob)}%</div><div class="fd-note">{safe(t("Rain chance", "Barish ka imkaan"))}</div></div><div><div class="fd-value">{safe(mm)} mm</div><div class="fd-note">{safe(t("Rainfall", "Barish"))}</div></div></div>'
        out.append(tile(t('Tomorrow’s rain (demo)' if demo else 'Tomorrow’s rain','Kal ki barish (demo)' if demo else 'Kal ki barish'),f'<span class="fd-pill {"fd-amber" if flag else "fd-green"}">{safe(status)}</span>{values}'))
    else:
        out.append(tile(t('Weather','Mausam'),f'<p>{safe(t("Forecast unavailable or not checked. Do not infer spray timing.","Forecast dastiyab nahin ya check nahin hua. Spray ka waqt andazay se na chunein."))}</p>'))
    steps=result.get(f'steps_{suffix}',[])
    if steps: out.append(tile(t('Recommended next steps','Aglay amali qadam'),list_html(steps,True)))
    prevention=card.get(f'prevention_{suffix}',[])
    if prevention: out.append(tile(t('Prevention','Bachao'),list_html(prevention)))
    if not healthy:
        advice=result.get(f'spray_advice_{suffix}') or card.get(f'spray_advice_{suffix}')
        out.append(tile(t('Spray guidance','Spray ka mashwara'),f'<p>{safe(advice)}</p>'))
        price=result.get('cost_range_pkr')
        # Display only an explicitly sourced range; no unsupported numeric costs.
        if price and result.get('cost_source'):
            cost=f'<div class="fd-value">{safe(price if "PKR" in str(price).upper() else f"PKR {price}")}</div><p>{safe(result["cost_source"])}</p>'
        else:
            cost=f'<p>{safe(t("Not available — team estimates lack a verified local price source.","Dastiyab nahin — team ki maqami qeemat ki tasdeeq nahin hui."))}</p>'
        out.append(tile(t('Estimated treatment cost / acre','Taqribi lagat / acre'),cost))
    st.html('<div class="fd-grid">'+''.join(out)+'</div>')
    st.caption(disclaimer)
    source = card.get('source_url')
    if source:
        st.caption(t('General background guidance (not Pakistan-specific chemical advice):','Aam rehnumai ka source (Pakistan-specific dawa ka mashwara nahin):')+f' [Extension reference]({source})')
    summary=result.get(f'summary_text_{suffix}')
    if summary:
        with st.expander(t('Copy or save summary','Khulasa copy ya save karein')):
            st.code(str(summary),language=None,wrap_lines=True)
            st.download_button(t('Save text summary','Khulasa save karein'),str(summary),'fasal-dost-summary.txt',mime='text/plain',on_click='ignore')


def render_footer(language: str) -> None:
    st.html(f'<div class="fd-footer">{safe(tr(language,"AI-assisted guidance, not a laboratory diagnosis. Always confirm with a local agriculture officer.","AI rehnumai hai, lab tashkhees nahin. Mukami agriculture officer se tasdeeq karein."))}<br>Weather: <a href="https://open-meteo.com/">Open-Meteo</a> · CC BY 4.0</div>')
