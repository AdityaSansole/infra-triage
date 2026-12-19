"""Shared dashboard design. HTML is limited to fixed labels and numeric readings."""
from base64 import b64encode

import streamlit as st

PAGES = {
    "Try an example": ("Diagnose an incident", "Explore a sample failure and see what to check first."),
    "Check my own log": ("Analyze your log", "Paste an error and add any readings you have from the same time."),
    "Past checks": ("Investigation history", "Revisit saved diagnoses and compare resource usage across checks."),
    "Live monitor": ("Live monitor", "Follow resource usage and application failures on this computer."),
    "Copilot": ("Infrastructure copilot", "Ask about live readings and investigate incidents from the background service."),
}

STYLE = """
<style>
[data-testid=stAppViewContainer],.stApp{background:#f4f7fb}
header[data-testid=stHeader],#MainMenu,footer{display:none}
.stMainBlockContainer{max-width:1640px;padding:0 36px 56px}
.stMainBlockContainer [data-testid=stVerticalBlock]{gap:1rem}
.stApp,.stApp p,.stApp input,.stApp textarea,.stApp button{font-family:Inter,"Segoe UI",Arial,sans-serif}
.stApp{color:#182940}
.stApp p{line-height:1.55}
.stApp h1,.stApp h2,.stApp h3{letter-spacing:-.035em;font-family:inherit}
.stApp h3{font-size:1.3rem}
.st-key-navbar{background:white;box-shadow:0 0 0 100vmax white;clip-path:inset(0 -100vmax);padding:0}
.st-key-navbar [data-testid=stHorizontalBlock]{align-items:center;min-height:76px}
.brand{display:flex;align-items:center;gap:10px;font-size:22px;font-weight:750;letter-spacing:-.9px;white-space:nowrap;color:#102544}
.brand b{color:#1766df}
.st-key-navbar [role=radiogroup]{display:flex;gap:4px;justify-content:flex-end;flex-wrap:wrap}
.st-key-navbar [role=radiogroup] label{margin:0;border-radius:9px;padding:10px 15px;color:#445571;cursor:pointer}
.st-key-navbar [role=radiogroup] label>:not(:last-child):not(input):not(:has(p)){position:absolute;opacity:0;width:1px;pointer-events:none}
.st-key-navbar [role=radiogroup] label{position:relative}
.st-key-navbar [role=radiogroup] p{font-weight:600;font-size:14px}
.st-key-navbar [role=radiogroup] label:hover{background:#f5f8fc}
.st-key-navbar label:has(input:checked){background:#e9f2ff;color:#125fcc}
.st-key-navbar label:has(input:focus-visible){outline:2px solid #317bed}
.hero{position:relative;overflow:hidden;border-radius:20px;background:radial-gradient(ellipse at 86% 40%,#144a82,transparent 51%),linear-gradient(110deg,#091e3f,#102f5f);color:white;padding:39px 42px;margin:10px 0 22px}
.hero>div{position:relative;width:64%}
.hero .eyebrow{color:#83e6f7;font-size:11px;letter-spacing:2px;font-weight:700;display:flex;align-items:center;gap:10px}
.eyebrow:before{content:"";width:22px;height:2px;background:#43d8ef}
.hero .headline{font-size:clamp(30px,3.5vw,45px);line-height:1.16;font-weight:720;letter-spacing:-1.6px;margin:13px 0 10px}
.hero .summary{color:#d0def3;font-size:16px;line-height:1.55}
.hero img{position:absolute;right:0;top:0;height:100%;width:43%;object-fit:contain;object-position:center}
.st-key-case,.st-key-snapshot,.st-key-outcome,.st-key-page{
background:#fff;border:1px solid #e0e7f1;border-radius:17px;padding:25px;box-shadow:0 3px 8px #1e416008}
.section-title{display:flex;align-items:center;gap:11px;margin-bottom:11px;font-size:19px;letter-spacing:-.45px;font-weight:700}
.section-title span{display:grid;place-items:center;background:#ebf3ff;width:36px;height:36px;border-radius:10px}
[data-testid=stWidgetLabel] p{font-weight:600;color:#34465f;font-size:14px}
.stApp [data-baseweb=select]>div,.stApp [data-baseweb=base-input]{border-radius:9px}
.stApp [data-baseweb=select]>div{min-height:46px;background:white;border-color:#d7e0ec}
.stApp [data-testid=stCaptionContainer] p{color:#576b85;font-size:13px}
.stApp [data-testid=stBaseButton-primary],.stApp [data-testid=stBaseButton-primaryFormSubmit]{background:#1766df;color:white;border:0;min-height:46px;border-radius:10px;box-shadow:0 3px 6px #1665dc22}
.stApp [data-testid=stBaseButton-primary]:hover{background:#1055c6}
.stApp button p{font-weight:600}
.stApp [data-testid=stMetric]{background:white;border-radius:13px;border-color:#dfe7f0}
.stApp details{border-color:#e0e7f1;border-radius:10px}
.terminal{margin-bottom:13px;background:#10243e;border-radius:10px;padding:15px 18px;color:#e3efff;font:14px/1.6 Consolas,monospace;overflow-wrap:anywhere}
.terminal span{color:#6be2d7;margin-right:10px;font-weight:bold}
.measure{margin:9px 0 20px}
.measure div,.restarts{display:flex;align-items:center;justify-content:space-between;font-size:14px;font-weight:550;color:#405575}
.measure strong,.restarts b{font-size:18px;color:#172944;font-variant-numeric:tabular-nums}
.measure i{display:block;background:#edf1f7;height:9px;border-radius:8px;overflow:hidden;margin-top:9px}
.measure i b{display:block;height:100%;border-radius:8px}
.restarts{border-top:1px solid #e3eaf4;padding-top:16px}
@media(max-width:950px){
.stMainBlockContainer{padding:0 18px 35px}
.st-key-navbar [role=radiogroup] label{padding:7px 8px}
.hero{padding:30px 24px}
.st-key-case,.st-key-snapshot,.st-key-page,.st-key-outcome{padding:18px}
}
@media(max-width:760px){
.st-key-navbar [data-testid=stHorizontalBlock]{display:block;padding:14px 0 10px}
.st-key-navbar [data-testid=stColumn]{width:100%;margin:0}
.st-key-navbar [role=radiogroup]{justify-content:flex-start;margin-top:10px}
.st-key-navbar [role=radiogroup] label{position:relative}
.st-key-navbar [role=radiogroup] p{font-size:13px}
.hero img{display:none}.hero>div{width:100%}.hero{margin-top:0}.hero .summary{font-size:14px}
}

.st-key-ragpanel{background:white;border:1px solid #d8e3f1;border-radius:16px;padding:21px;margin-top:10px;box-shadow:0 4px 15px #0a315309}
.st-key-ragpanel .section-title{margin:0;color:#163564}
.st-key-ragpanel .section-title span{background:#e5f0ff}
.st-key-ragpanel [data-testid=stChatMessage]{padding:12px 8px;gap:8px}
.st-key-ragpanel [data-testid=stText]{font:15px/1.55 "Segoe UI",Arial,sans-serif;white-space:pre-wrap;overflow-wrap:anywhere}
.st-key-ragpanel [data-testid=stChatInput]{border:1px solid #adc6eb;border-radius:13px}
.st-key-ragpanel [data-testid=stButton] button{justify-content:flex-start;text-align:left;background:#f4f8ff;color:#1a54a6;border:1px solid #dbe8fc;padding:9px 12px}
.st-key-ragpanel [data-testid=stButton] button:hover{background:#e9f2ff}
.st-key-ragpanel a{overflow-wrap:anywhere}
@media(min-width:1101px){
[data-testid=stColumn]:has(.st-key-ragpanel){position:sticky;top:6px;align-self:flex-start}
}
@media(max-width:1100px){
[data-testid=stHorizontalBlock]:has(> [data-testid=stColumn] .st-key-ragpanel){flex-wrap:wrap}
[data-testid=stColumn]:has(.st-key-ragpanel),[data-testid=stColumn]:has(.hero){min-width:100%}
.st-key-navbar [data-testid=stHorizontalBlock]{flex-wrap:wrap}
.st-key-navbar [data-testid=stColumn]{min-width:fit-content}
}
</style>
"""


def svg(body, width=20, height=20, view="0 0 24 24", color="#1766df"):
    raw = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{view}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">{body}</svg>'
    return '<img alt="" src="data:image/svg+xml;base64,' + b64encode(raw.encode()).decode() + '">'


def illustration():
    art = """<defs>
    <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1" fill="#69b8ff" opacity=".33"/></pattern>
    <linearGradient id="top" x2="1" y2="1"><stop stop-color="#267fff"/><stop offset="1" stop-color="#173c8c"/></linearGradient>
    <linearGradient id="side"><stop stop-color="#10356d"/><stop offset="1" stop-color="#0a2051"/></linearGradient>
    </defs><rect width="480" height="230" fill="url(#grid)" stroke="none"/>
    <g stroke="#459dff" stroke-width="1.2"><path d="M8 168h65l61-34h98M85 28l117 67m86 41 121 68h76M313 95l95-53h75M45 213l143-80M310 110h120l53-30"/>
    <path stroke="#54f3e8" d="M55 94h45l10-12 13 30 13-49 13 31h49"/>
    </g>"""
    for x, y in [(73,168),(85,28),(408,42),(409,204),(430,110),(55,94)]:
        art += f'<circle cx="{x}" cy="{y}" r="8" fill="#248efe" stroke="none" opacity=".4"/><circle cx="{x}" cy="{y}" r="3" fill="#79fff4" stroke="none"/>'
    for y in (134, 96, 58):
        art += f"""<g transform="translate(253 {y})" stroke="#66bfff" stroke-width="1.4">
        <path fill="url(#side)" d="M-81 0v25l81 43 81-43V0z"/>
        <path fill="#194eab" d="M0 43v25l81-43V0z"/>
        <path fill="url(#top)" d="M-81 0 0-42 81 0 0 43z"/>
        <path stroke="#80fff4" stroke-width="3" d="M-67 19l18 10m6 3 4 2"/>
        <path d="M16 47l52-27" stroke="#49c6ff"/>
        <circle cx="-15" cy="47" r="2.7" fill="#75ffe7" stroke="none"/></g>"""
    art += '<path d="M220 58l33-17 33 17-33 17z" stroke="#98eaff" fill="#2077ef"/><path d="M238 58h8l5-7 6 14 4-7h8" stroke="white"/>'
    return svg(art, 480, 230, "0 0 480 230")


def shell():
    st.html(STYLE)
    with st.container(key="navbar"):
        brand, nav, switch = st.columns([1.25, 5, 1], vertical_alignment="center")
        logo = svg('<rect width="24" height="24" rx="7" fill="#1766df" stroke="none"/><path d="M4 12h4l2-6 4 12 2-6h4"/>', 36, 36, color="white")
        brand.markdown(f'<div class="brand">{logo}<div>Infra<b>Triage</b></div></div>', unsafe_allow_html=True)
        mode = nav.radio("Choose a task", list(PAGES), horizontal=True, label_visibility="collapsed")
        opened = switch.toggle("Assistant", value=True, key="show_assistant")
    return mode, opened


def banner(mode):
    title, subtitle = PAGES[mode]
    st.markdown(f'<section class="hero">{illustration()}<div><div class="eyebrow">LINUX &amp; KUBERNETES</div><div class="headline" role="heading" aria-level="1">{title}</div><div class="summary">{subtitle}</div></div></section>', unsafe_allow_html=True)


def section(title, path):
    icon = svg(f'<path d="{path}"/>')
    st.markdown(f'<div class="section-title"><span>{icon}</span>{title}</div>', unsafe_allow_html=True)


def snapshot(values):
    section("Resource snapshot", "M2 12h5l3-8 4 16 3-8h5")
    st.caption("Sample readings at the time of the error")
    parts = []
    for name, value, color in zip(("CPU usage", "Memory usage", "Disk usage"), values, ("#2075ef", "#7956dc", "#0aa99b")):
        label = "Unknown" if value is None else f"{value:g}%"
        if value is not None and value >= 90:
            color = "#ed8138"
        parts.append(f'<div class="measure"><div>{name}<strong>{label}</strong></div><i><b style="width:{value or 0}%;background:{color}"></b></i></div>')
    parts.append(f'<div class="restarts">Container restarts<b>{values[3]}</b></div>')
    st.markdown("".join(parts), unsafe_allow_html=True)
