"""Native Streamlit theme + scoped presentation styles.

The app's real theme selector is in the Streamlit ⋮ menu (System/Light/Dark).
Both palettes live in .streamlit/config.toml. Custom HTML inherits native text
color and uses transparent/color-mixed surfaces, so no rerun or JS is needed.
"""
import streamlit as st


def inject_styles() -> None:
    st.html("""
    <style>
    :root { --fd-radius: 1rem; --fd-gap: .85rem; --fd-focus: #CA9A08; }
    [data-testid="stMainBlockContainer"] { max-width: 1160px; padding-top: 4.25rem; padding-bottom: 2rem; }
    .fd-brand { display:flex; align-items:center; gap:.7rem; font-size:1.4rem; font-weight:800; letter-spacing:-.045em; }
    .fd-mark { display:grid; place-items:center; width:2.65rem; height:2.65rem; border-radius:.8rem; background:#166534; color:white; flex:none; }
    .fd-hero { position:relative; overflow:hidden; display:grid; grid-template-columns: minmax(0,1fr) auto; align-items:center; gap:1rem; padding:clamp(1.15rem,3vw,2.2rem); border-radius:1.35rem; background:linear-gradient(115deg,#103B25,#166534 72%,#207547); color:#F1F5F2; }
    .fd-hero h1 { font-size:clamp(1.65rem,3.3vw,2.65rem); line-height:1.12; letter-spacing:-.045em; margin:0 0 .65rem; padding:0; color:inherit; max-width:22ch; }
    .fd-hero p { margin:0; color:#ECFDF5; max-width:55ch; font-size:1rem; line-height:1.55; }
    .fd-glass { display:grid; gap:.35rem; padding:1rem 1.2rem; border:1px solid #ffffff55; border-radius:1rem; background:#ffffff12; backdrop-filter:blur(7px); color:#F1F5F2; }
    .fd-glass strong {font-size:1rem; color:inherit;}
    .fd-glass small {font-size:.8rem; color:inherit;}
    .fd-grid { display:grid; grid-template-columns:repeat(12,minmax(0,1fr)); gap:var(--fd-gap); align-items:stretch; }
    .fd-card { grid-column:span 6; min-width:0; padding:1.1rem 1.2rem; border:1px solid color-mix(in srgb,currentColor 22%,transparent); border-radius:var(--fd-radius); background:color-mix(in srgb,currentColor 3%,transparent); color:inherit; overflow-wrap:anywhere; }
    .fd-wide { grid-column:span 8; } .fd-compact { grid-column:span 4; } .fd-full { grid-column:1/-1; }
    .fd-card h3 { color:inherit; font-size:1rem; margin:0 0 .65rem; padding:0; font-weight:700; }
    .fd-title { font-size:clamp(1.5rem,3vw,2.1rem); line-height:1.16; font-weight:800; letter-spacing:-.04em; margin:.5rem 0; }
    .fd-kicker { font-size:.76rem; font-weight:650; text-transform:uppercase; letter-spacing:.07em; margin-bottom:.45rem; }
    .fd-meta { font-size:.86rem; line-height:1.5; } .fd-note { font-size:.79rem; line-height:1.5; margin:.6rem 0 0; }
    .fd-pill { display:inline-flex; align-items:center; padding:.3rem .65rem; border-radius:99px; border:1px solid currentColor; font-size:.76rem; font-weight:700; }
    .fd-green { background:#166534; color:#fff; border-color:#166534; } .fd-amber { background:#FACC15; color:#302402; border-color:#A16207; } .fd-red { background:#991B1B; color:#fff; border-color:#991B1B; }
    .fd-score { font-weight:800; font-size:1.65rem; font-variant-numeric:tabular-nums; }
    .fd-meter { height:.65rem; border-radius:99px; overflow:hidden; background:color-mix(in srgb,currentColor 15%,transparent); margin:.5rem 0; }
    .fd-meter span { display:block; height:100%; background:#22C55E; border-radius:99px; }
    .fd-values { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.75rem; margin:.5rem 0; }
    .fd-value {font-size:1.6rem; font-weight:750; line-height:1.1; font-variant-numeric:tabular-nums;}
    .fd-card ol,.fd-card ul { padding-left:1.3rem; margin:.5rem 0 0; } .fd-card li { margin:.5rem 0; line-height:1.5; color:inherit; }
    .fd-card p { color:inherit; line-height:1.55; margin:.45rem 0; }
    .fd-agent-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.65rem; margin:.25rem 0; }
    .fd-agent { min-width:0; border:1px solid color-mix(in srgb,currentColor 20%,transparent); border-radius:.85rem; padding:.75rem; overflow-wrap:anywhere; }
    .fd-agent strong {display:block;font-size:.91rem;margin-bottom:.45rem;}
    .fd-footer { font-size:.78rem; margin:1rem 0; text-align:center; line-height:1.55; }
    .st-key-fd_crop [role="radiogroup"] {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem;}
    .st-key-fd_crop [role="radiogroup"] label {padding:.8rem; min-height:3.5rem; border:1px solid color-mix(in srgb,currentColor 30%,transparent);border-radius:.8rem;margin:0; }
    .st-key-fd_crop [role="radiogroup"] label:has(input:checked) {border:2px solid #22C55E;background:color-mix(in srgb,#22C55E 12%,transparent);}
    [data-testid="stFileUploaderDropzone"] { min-height:7rem; border:1px dashed color-mix(in srgb,currentColor 38%,transparent); border-radius:1rem; }
    [data-testid="stButton"] button, [data-testid="stDownloadButton"] button { min-height:44px; }
    [data-testid="stBaseButton-primary"]:not(:disabled) {background:#166534;color:#FFFFFF;border-color:#22C55E;font-weight:700;}
    [data-testid="stBaseButton-primary"]:not(:disabled):hover {background:#14532D;color:#FFFFFF;}
    [data-testid="stBaseButton-primary"]:not(:disabled) p {color:inherit;}
    [data-testid="stMetric"] {min-width:0;}

    button:focus-visible, input:focus-visible, [role="combobox"]:focus-visible {outline:3px solid var(--fd-focus); outline-offset:2px;}
    @media(max-width:820px) { .fd-wide,.fd-compact {grid-column:span 6;} }
    @media(max-width:640px) {
      [data-testid="stMainBlockContainer"] {padding:4rem .85rem 2rem;}
      .fd-hero {grid-template-columns:1fr;} .fd-glass {display:none;}
      .fd-grid {grid-template-columns:1fr;} .fd-card {grid-column:1/-1;padding:1rem;}
      .fd-agent-grid {grid-template-columns:1fr;} .fd-agent {display:flex;align-items:center;justify-content:space-between;gap:.5rem;}
      .fd-agent strong {margin:0;}
    }
    @media(prefers-reduced-motion:reduce) { .fd-card,.fd-hero {animation:none;transition:none;} }
    </style>
    """)
