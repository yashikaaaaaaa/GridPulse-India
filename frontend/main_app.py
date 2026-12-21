import asyncio
import base64
import hashlib
import html
import io
import json
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import speech_recognition as sr
import streamlit as st
import streamlit.components.v1 as components


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

DATA_LAB_ENABLED = os.getenv(
    "GRIDPULSE_ENABLE_DATA_LAB", "false"
).strip().lower() in {"1", "true", "yes", "on"}

st.set_page_config(
    page_title="GridPulse India | Electricity Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_URL = "http://127.0.0.1:8000"
ASSETS_DIR = ROOT / "frontend" / "assets"
GEOJSON_PATH = ASSETS_DIR / "india-states-simplified.geojson"

try:
    from execution.query_engine import DATABASE_PATH
except Exception:
    DATABASE_PATH = ROOT / "data" / "processed" / "gridpulse.duckdb"

from translation.language_config import LANGUAGES
from translation.translation_service import GridPulseTranslationService
from frontend.reporting import (
    available_week_ranges,
    weekly_fuel_generation,
)
from frontend.account_ui import (
    AUTH_COOKIE_NAME,
    clear_sensitive_form_state,
    render_history,
    render_settings,
)
from frontend.bill_extraction import (
    BILL_FIELD_GROUPS,
    BILL_FIELD_LABELS,
    extract_electricity_bill,
    validate_bill_fields,
)
from frontend.data_laboratory import render_project_data_lab
from backend.services.account_service import AccountError, AccountService
from streamlit_cookies_controller import CookieController
from weather.weather_service import (
    fetch_weather,
    request_weather,
    weather_request_error,
)


# ============================================================
# 2. VOICE LANGUAGE CONFIGURATION
# ============================================================

# Speech recognition locales are separate from translation model codes.
VOICE_LANGUAGES = {
    "English": "en-IN",
    "Hindi": "hi-IN",
    "Kannada": "kn-IN",
    "Bengali": "bn-IN",
    "Tamil": "ta-IN",
    "Telugu": "te-IN",
    "Marathi": "mr-IN",
    "Gujarati": "gu-IN",
    "Malayalam": "ml-IN",
    "Punjabi": "pa-IN",
    "Odia": "or-IN",
    "Assamese": "as-IN",
}
TTS_LANGUAGES = VOICE_LANGUAGES.copy()


# ============================================================
# 3. SESSION STATE
# ============================================================

DEFAULT_STATE = {
    "current_page": "Dashboard",
    "global_language": "English",
    "home_question": "",
    "agent_question": "",
    "home_response": None,
    "agent_response": None,
}
for state_key, default_value in DEFAULT_STATE.items():
    if state_key not in st.session_state:
        st.session_state[state_key] = default_value

ACCOUNT_SERVICE = AccountService()
COOKIE_CONTROLLER = CookieController(key="gridpulse_identity_cookies")
COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "true").strip().lower() in {
    "1", "true", "yes",
}
GUEST_COOKIE_NAME = "gp_guest_identity"
COOKIE_VALUES = COOKIE_CONTROLLER.getAll()
IDENTITY_READY = isinstance(COOKIE_VALUES, dict)
if IDENTITY_READY:
    GUEST_TOKEN = COOKIE_VALUES.get(GUEST_COOKIE_NAME)
    if not GUEST_TOKEN or not ACCOUNT_SERVICE.resolve_guest(str(GUEST_TOKEN)):
        GUEST_TOKEN, CURRENT_GUEST_ID = ACCOUNT_SERVICE.create_guest()
        COOKIE_CONTROLLER.set(
            GUEST_COOKIE_NAME,
            GUEST_TOKEN,
            expires=datetime.now(timezone.utc) + timedelta(days=365),
            secure=COOKIE_SECURE,
            same_site="strict",
        )
    else:
        CURRENT_GUEST_ID = ACCOUNT_SERVICE.resolve_guest(str(GUEST_TOKEN))
    SESSION_TOKEN = COOKIE_VALUES.get(AUTH_COOKIE_NAME)
    CURRENT_USER = ACCOUNT_SERVICE.resolve_session(
        str(SESSION_TOKEN) if SESSION_TOKEN else None
    )
    if SESSION_TOKEN and not CURRENT_USER:
        ACCOUNT_SERVICE.revoke_session(str(SESSION_TOKEN))
        COOKIE_CONTROLLER.remove(
            AUTH_COOKIE_NAME,
            secure=COOKIE_SECURE,
            same_site="strict",
        )
        SESSION_TOKEN = None
else:
    GUEST_TOKEN = None
    CURRENT_GUEST_ID = ""
    SESSION_TOKEN = None
    CURRENT_USER = None

clear_sensitive_form_state()

# ============================================================
# 4. DECORATIVE SVG ARTWORK
# ============================================================

HERO_SVG = r'''<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="250" viewBox="0 0 1100 250">
<defs><linearGradient id="g" x1="0" x2="1"><stop stop-color="#00BFFF" stop-opacity="0"/><stop offset=".45" stop-color="#00BFFF" stop-opacity=".9"/><stop offset="1" stop-color="#1579FF" stop-opacity=".18"/></linearGradient><filter id="glow"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<g fill="none" stroke="url(#g)" stroke-width="2" opacity=".78" filter="url(#glow)">
<path d="M0 188 H260 L282 188 L295 177 L306 194 L319 155 L332 189 L350 188 H1100"/>
<path d="M530 190 L560 190 L586 80 L612 190 M560 190 L586 80 L612 190 M548 146 H625 M555 120 H618 M565 98 H608 M586 80 V190 M530 190 L586 130 L642 190 M548 146 L624 146 M560 120 L612 120"/>
<path d="M720 190 L740 105 L760 190 M740 105 L760 190 M727 151 H753 M733 130 H747 M740 105 V190 M720 190 L740 151 L760 190"/>
<path d="M825 190 L848 72 L871 190 M848 72 L871 190 M833 151 H863 M839 124 H857 M844 96 H852 M848 72 V190 M825 190 L848 151 L871 190"/>
<path d="M945 190 L963 108 L981 190 M963 108 L981 190 M950 151 H976 M956 129 H970 M963 108 V190 M945 190 L963 151 L981 190"/>
<path d="M1030 190 L1048 90 L1066 190 M1048 90 L1066 190 M1037 148 H1059 M1043 120 H1053 M1048 90 V190 M1030 190 L1048 148 L1066 190"/>
</g><path d="M0 218 Q220 208 390 220 T760 218 T1100 217" fill="none" stroke="#0EAFFF" stroke-width="2" opacity=".45"/>
</svg>'''

LOGO_SVG = r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 72" role="img" aria-label="GridPulse lightning logo">
<defs>
  <linearGradient id="gpBoltGradient" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#9AF5FF"/>
    <stop offset="0.42" stop-color="#18D8FF"/>
    <stop offset="1" stop-color="#0878FF"/>
  </linearGradient>
  <filter id="gpBoltGlow" x="-80%" y="-80%" width="260%" height="260%">
    <feGaussianBlur stdDeviation="4.2" result="blur"/>
    <feColorMatrix in="blur" type="matrix" values="0 0 0 0 0.02 0 0 0 0 0.62 0 0 0 0 1 0 0 0 0.9 0" result="cyanGlow"/>
    <feMerge><feMergeNode in="cyanGlow"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
</defs>
<path d="M39 2 8 39h20l-5 31 34-43H35z" fill="url(#gpBoltGradient)" stroke="#A8F5FF" stroke-width="1.25" stroke-linejoin="round" filter="url(#gpBoltGlow)"/>
<path d="m37 10-19 25h13l-2 17 20-26H36z" fill="#E7FCFF" opacity=".18"/>
</svg>'''


SIDEBAR_SVG = r'''<svg xmlns="http://www.w3.org/2000/svg" width="500" height="260" viewBox="0 0 500 260">
<defs><linearGradient id="s" x1="0" x2="1"><stop stop-color="#00BFFF" stop-opacity=".02"/><stop offset="1" stop-color="#00BFFF" stop-opacity=".85"/></linearGradient><filter id="f"><feGaussianBlur stdDeviation="2"/></filter></defs>
<g stroke="url(#s)" stroke-width="2" fill="none" opacity=".8">
<path d="M0 214 H500 M50 214 L98 65 L146 214 M98 65 L146 214 M67 162 H129 M78 128 H118 M88 96 H108 M98 65 V214 M50 214 L98 162 L146 214"/>
<path d="M210 214 L249 95 L288 214 M249 95 L288 214 M223 164 H275 M235 130 H263 M249 95 V214 M210 214 L249 164 L288 214"/>
<path d="M355 214 L390 120 L425 214 M390 120 L425 214 M367 168 H413 M379 142 H401 M390 120 V214 M355 214 L390 168 L425 214"/>
</g><path d="M0 235 Q120 210 230 235 T500 232" fill="none" stroke="#00BFFF" stroke-width="2" opacity=".8" filter="url(#f)"/>
</svg>'''


ROBOT_SVG = r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 210" width="240" height="210">
<defs><linearGradient id="rb" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#42E7FF"/><stop offset="1" stop-color="#287BFF"/></linearGradient><filter id="rg"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<path d="M120 15v18" stroke="#35D8FF" stroke-width="5" stroke-linecap="round"/><circle cx="120" cy="11" r="7" fill="#31DFFF" filter="url(#rg)"/>
<rect x="48" y="36" width="144" height="112" rx="34" fill="#0B2C54" stroke="url(#rb)" stroke-width="5" filter="url(#rg)"/>
<rect x="63" y="53" width="114" height="74" rx="23" fill="#06172F" stroke="#1C8DD4" stroke-width="2"/>
<ellipse cx="91" cy="87" rx="10" ry="14" fill="#45E9FF" filter="url(#rg)"/><ellipse cx="149" cy="87" rx="10" ry="14" fill="#45E9FF" filter="url(#rg)"/>
<path d="M99 109q21 15 42 0" fill="none" stroke="#B6F8FF" stroke-width="4" stroke-linecap="round"/>
<path d="M48 81H29M192 81h19" stroke="#39D9FF" stroke-width="6" stroke-linecap="round"/><circle cx="25" cy="81" r="7" fill="#168BFF"/><circle cx="215" cy="81" r="7" fill="#168BFF"/>
<rect x="79" y="151" width="82" height="42" rx="16" fill="#0B2C54" stroke="#168BFF" stroke-width="4"/><path d="M93 169h54" stroke="#36DFFF" stroke-width="5" stroke-linecap="round"/><path d="M91 193l-13 12m71-12 13 12" stroke="#39D9FF" stroke-width="6" stroke-linecap="round"/>
<path d="M16 43q12-14 25-7M199 36q14-7 25 7" fill="none" stroke="#168BFF" stroke-width="3" stroke-linecap="round" opacity=".8"/>
</svg>'''

def svg_data_uri(svg_text: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg_text.encode("utf-8")).decode("ascii")


hero_uri = svg_data_uri(HERO_SVG)
sidebar_uri = svg_data_uri(SIDEBAR_SVG)
HERO_IMAGE_PATH = ASSETS_DIR / "gridpulse_power_background.png"
hero_photo_uri = ""
if HERO_IMAGE_PATH.exists():
    hero_photo_uri = "data:image/png;base64," + base64.b64encode(HERO_IMAGE_PATH.read_bytes()).decode("ascii")
if "ui_theme" not in st.session_state:
    st.session_state.ui_theme = "Dark"


# ============================================================
# 5. VISUAL DESIGN SYSTEM
# ============================================================

st.markdown(
f"""
<style>
:root {{
  --gp-bg: #030F22;
  --gp-panel: #071A34;
  --gp-panel2: #0B2344;
  --gp-border: #1266A4;
  --gp-cyan: #14C8FF;
  --gp-blue: #1689FF;
  --gp-purple: #A56BFF;
  --gp-text: #F2F8FF;
  --gp-muted: #A9BED6;
}}
.stApp {{ background: radial-gradient(ellipse at 76% 8%, #092B55 0%, #04152C 33%, #020D1E 75%); color:var(--gp-text); }}
[data-testid="stHeader"] {{ background:rgba(2,13,30,.72); }}
[data-testid="stToolbar"] {{ right:1rem; }}
.main .block-container {{ max-width:1800px; padding: .55rem 1.1rem 2rem 1.1rem; }}

/* Sidebar: branded, deep-blue and illustrated */
[data-testid="stSidebar"] {{
  background: linear-gradient(180deg,#061A37 0%,#06152D 70%,#031126 100%);
  border-right:1px solid #15558D;
  min-width:245px;
}}
[data-testid="stSidebar"] > div:first-child {{ padding-top:.7rem; }}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{ color:#C6D8EB; }}
[data-testid="stSidebar"] [data-testid="stRadio"] > label {{ display:none; }}
[data-testid="stSidebar"] div[role="radiogroup"] {{ gap:5px; }}
[data-testid="stSidebar"] div[role="radiogroup"] label {{
  background:rgba(9,35,69,.28);
  border:1px solid transparent;
  border-radius:12px;
  padding:10px 10px;
  margin:1px 0;
  transition:all .16s ease;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{ background:#0D315B; border-color:#126BB0; }}
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{
  background:linear-gradient(100deg,#0758A8,#0A2F65 76%);
  border:1px solid #12BFFF;
  box-shadow:0 0 17px rgba(0,174,255,.25), inset 3px 0 #19D0FF;
}}
[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {{ margin-right:9px; }}
.gp-brand {{ padding:18px 8px 19px 8px; border-bottom:1px solid #17456D; margin-bottom:16px; }}
.gp-brand-lockup {{ display:flex; align-items:center; gap:10px; min-height:62px; }}
.gp-logo-svg {{ width:55px; min-width:55px; height:62px; display:flex; align-items:center; justify-content:center; }}
.gp-logo-svg svg {{ width:54px; height:62px; overflow:visible; filter:drop-shadow(0 0 9px rgba(0,190,255,.55)); }}
.gp-brand-copy {{ display:flex; flex-direction:column; justify-content:center; line-height:1; }}
.gp-brand-name {{ font-size:20px; font-weight:850; letter-spacing:1.15px; color:#F5FAFF; white-space:nowrap; text-shadow:0 0 12px rgba(36,175,255,.22); }}
.gp-brand-country {{ color:#20CFFF; font-size:10px; font-weight:800; letter-spacing:4.2px; margin-top:6px; }}
.gp-brand-sub {{ color:#B5C9DF; font-size:11px; line-height:1.35; margin-left:65px; margin-top:2px; }}
.gp-sidebar-footer {{ margin-top:22px; padding:5px 3px 0; background-image:url('{sidebar_uri}'); background-size:100% auto; background-repeat:no-repeat; background-position:bottom center; min-height:170px; display:flex; align-items:flex-end; }}
.gp-sidebar-motto {{ color:#53D4FF; font-style:italic; font-size:13px; line-height:1.45; text-shadow:0 0 12px #047EC5; padding-bottom:12px; }}

/* Global header */
.gp-topbar {{ border:1px solid #17639D; background:linear-gradient(90deg,rgba(5,25,52,.94),rgba(7,38,75,.76)); border-radius:24px; padding:4px 11px; box-shadow:0 0 15px rgba(0,155,255,.09); }}
 .gp-profile {{ width:38px; height:38px; border-radius:50%; display:flex; align-items:center; justify-content:center; background:linear-gradient(145deg,#13C8FF,#0873DB); color:white; font-weight:800; font-size:17px; box-shadow:0 0 16px rgba(0,162,255,.45); margin:0 auto; transform:translateY(-7px); }}

/* Hero */
.gp-hero {{
 background-image:linear-gradient(90deg,rgba(2,12,29,.94) 0%,rgba(3,18,40,.76) 43%,rgba(3,17,38,.20) 100%),url('{hero_photo_uri or hero_uri}');
 background-size:cover; background-position:center 55%;
 border-radius:16px; padding:19px 24px 21px; min-height:145px; background-position:center 52%; box-shadow:inset 0 -3px 0 rgba(0,190,255,.55),0 0 22px rgba(0,140,255,.10);
 border:1px solid rgba(12,117,181,.28); margin:2px 0 13px;
}}
.gp-hero h1 {{ color:#F4F9FF!important; font-size:31px; margin:0 0 1px 0; font-weight:800; }}
.gp-hero p {{ color:#D2E7F8!important; margin:0; font-size:14px; }}
.gp-cyan {{ color:#13C9F7; }}

/* KPI cards */
.gp-kpi {{
 position:relative; min-height:120px; overflow:hidden; padding:13px 15px 11px;
 border:1px solid #117EC0; border-radius:15px;
 background:linear-gradient(140deg,rgba(9,37,73,.98),rgba(3,20,43,.98));
 box-shadow:inset 0 0 20px rgba(0,147,255,.055),0 0 9px rgba(0,145,255,.08);
}}
.gp-kpi:after {{ content:""; position:absolute; width:130px; height:60px; right:-28px; bottom:-30px; border:2px solid rgba(0,194,255,.30); border-radius:50%; transform:rotate(-18deg); filter:blur(1px); }}
.gp-kpi-top {{ display:flex; justify-content:space-between; align-items:center; gap:6px; }}
.gp-kpi-title {{ color:#9FEAFF; font-size:12px; font-weight:750; }}
.gp-kpi-icon {{ font-size:28px; color:#1ACBFF; text-shadow:0 0 13px #008BFF; }}
.gp-kpi-value {{ color:#FFFFFF; font-size:23px; font-weight:800; letter-spacing:.1px; margin-top:7px; line-height:1.16; }}
.gp-kpi-sub {{ color:#9DB6CE; font-size:10px; margin-top:7px; }}
.gp-kpi-red {{ border-color:#8148A8; background:linear-gradient(140deg,rgba(42,23,57,.94),rgba(16,20,46,.98)); }}
.gp-kpi-red .gp-kpi-icon {{ color:#FF626D; text-shadow:0 0 12px #FF4656; }}
.gp-kpi-cyan {{ border-color:#0A9AC4; }}

/* Panel/card shells */
[data-testid="stVerticalBlockBorderWrapper"] > div {{ border-color:#164D76!important; border-radius:15px!important; background:linear-gradient(145deg,rgba(7,28,55,.88),rgba(4,18,38,.90)); }}
.gp-robot-wrap {{ display:flex; align-items:center; justify-content:center; gap:12px; padding:2px 0 8px; }}
.gp-robot-wrap svg {{ width:116px; height:102px; filter:drop-shadow(0 0 10px rgba(0,190,255,.35)); }}
.gp-robot-caption {{ color:#BFEFFF; font-size:12px; font-weight:700; line-height:1.35; }}
.gp-panel-title {{ color:#36CDF7; font-size:16px; font-weight:800; margin-bottom:2px; }}
.gp-panel-sub {{ color:#9EB6CE; font-size:11px; margin-bottom:8px; }}
.gp-answer {{ background:#0B2B50!important; border:1px solid #1979B3; border-radius:12px; padding:13px 14px; color:#F2F8FF!important; font-size:13px; line-height:1.65; white-space:pre-wrap; overflow-wrap:anywhere; }}
.gp-answer, .gp-answer * {{ color:#F2F8FF!important; -webkit-text-fill-color:#F2F8FF!important; }}
.gp-chat-bubble {{ background:linear-gradient(135deg,#103965,#0B274A); border:1px solid #1A5C91; border-radius:13px 13px 13px 4px; padding:11px 12px; color:#F2F8FF; font-size:12px; line-height:1.55; margin:7px 0; }}
.gp-online {{ color:#5AF0A5; background:rgba(17,165,91,.14); padding:4px 9px; border-radius:18px; font-size:10px; font-weight:750; }}
.gp-agent-welcome {{ background:linear-gradient(135deg,#102F56,#0A2343); border:1px solid #1B5E91; border-radius:14px 14px 14px 4px; padding:14px 16px; color:#EAF6FF; font-size:13px; line-height:1.6; margin:10px 0 14px; }}
.gp-user-bubble {{ max-width:82%; margin:12px 0 12px auto; padding:12px 15px; border:1px solid #197BB8; border-radius:14px 14px 4px 14px; background:linear-gradient(135deg,#075A91,#123F78); color:#FFFFFF; font-size:13px; line-height:1.55; }}
.gp-analysis-head {{ color:#79F0B1; background:rgba(23,160,103,.12); border:1px solid rgba(58,220,150,.35); border-radius:10px; padding:9px 12px; font-size:13px; font-weight:750; margin:8px 0; }}

.gp-chip {{ border:1px solid #1873B1; background:#09264A; border-radius:18px; padding:5px 9px; color:#D8F2FF; font-size:10px; }}
.gp-insight {{ color:#E5F1FC; font-size:12px; line-height:1.5; margin:8px 0; }}
.gp-weather-hero {{ display:flex; justify-content:space-between; align-items:center; gap:20px; padding:25px 28px; margin:12px 0; border:1px solid #197AB6; border-radius:18px; background:linear-gradient(115deg,rgba(4,20,47,.98),rgba(8,56,99,.94)); box-shadow:0 0 24px rgba(0,153,255,.14); }}
.gp-weather-place {{ color:#A9E8FF; font-size:14px; font-weight:700; }}
.gp-weather-temp {{ color:#FFFFFF; font-size:48px; font-weight:850; line-height:1.15; }}
.gp-weather-desc {{ color:#D9ECFA; font-size:13px; }}
.gp-weather-icon {{ font-size:76px; filter:drop-shadow(0 0 12px rgba(66,190,255,.35)); }}
.gp-forecast-day {{ min-height:104px; text-align:center; border:1px solid #1A5A87; border-radius:12px; padding:12px 5px; background:linear-gradient(145deg,#0C2C50,#071D39); color:#BBDCF2; }}
.gp-forecast-day strong {{ display:block; color:#FFFFFF; font-size:21px; margin:7px 0 1px; }}
.gp-forecast-day span {{ display:block; color:#8FB4D2; font-size:12px; }}
.gp-forecast-day small {{ display:block; color:#65D7F5; margin-top:8px; }}

.gp-tip {{ color:#DCEBFA; font-size:12px; line-height:1.5; margin:8px 0; }}

/* Inputs and controls */
.stTextInput input, .stTextArea textarea {{ background:#061D39!important; color:#F3F9FF!important; -webkit-text-fill-color:#F3F9FF!important; border:1px solid #21618E!important; border-radius:10px!important; caret-color:#19C9FF!important; }}
.stTextInput input::placeholder, .stTextArea textarea::placeholder {{ color:#9BB4CE!important; -webkit-text-fill-color:#9BB4CE!important; opacity:1!important; }}
.stTextInput label, .stTextArea label {{ color:#D7E8F8!important; }}
[data-baseweb="select"] > div {{ background:#071E3B; border-color:#23618E; color:#F5FAFF; }}
[data-testid="stAudioInput"] {{ background:#092443; border:1px solid #1A6498; border-radius:10px; padding:5px; }}
.stButton > button, .stFormSubmitButton > button {{ background:linear-gradient(100deg,#057DC4,#08BCE8); color:#FFFFFF!important; border:1px solid #20BFEF; border-radius:10px; font-weight:700; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{ border-color:#8BEAFF; box-shadow:0 0 12px rgba(0,190,255,.25); color:#FFFFFF!important; }}
[data-testid="stDataFrame"] {{ border:1px solid #245174; border-radius:10px; }}
[data-testid="stPlotlyChart"] {{ background:transparent; }}
[data-testid="stAlert"] {{ border-radius:10px; }}
hr {{ border-color:#173D60!important; }}

/* Hide default Streamlit chrome */
#MainMenu {{ visibility:hidden; }}
footer {{ visibility:hidden; }}
[data-testid="stDeployButton"] {{ display:none; }}
</style>
""", unsafe_allow_html=True)


# Apply the selected appearance on every page, not only while Settings is open.
if st.session_state.get("ui_theme", "Dark") == "Light":
    st.markdown("""<style>
    .stApp{background:linear-gradient(135deg,#f6f4ef,#eeece6)!important;color:#282621!important;color-scheme:light}
    [data-testid='stHeader']{background:rgba(248,247,243,.98)!important}
    .stApp p,.stApp label,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp li,.stApp span{color:#292821}
    [data-testid='stVerticalBlockBorderWrapper']>div{background:#fffefa!important;border:1px solid #d5d0c5!important;box-shadow:0 3px 12px rgba(45,40,30,.08)!important}
    [data-testid='stSidebar']{background:linear-gradient(180deg,#f3f0e9,#e9e5dc)!important;border-right:1px solid #d0c9bc!important}
    [data-testid='stSidebar'] p,[data-testid='stSidebar'] label{color:#292821!important}
    [data-testid='stSidebar'] div[role='radiogroup'] label{background:#f8f6f1!important;border-color:transparent!important}
    [data-testid='stSidebar'] div[role='radiogroup'] label:has(input:checked){background:#e2ddd2!important;border-color:#8f382e!important;box-shadow:inset 3px 0 #8f382e!important}
    .gp-brand-name,.gp-brand-sub{color:#292821!important;text-shadow:none!important}
    .gp-brand-country,.gp-sidebar-motto{color:#85382f!important;text-shadow:none!important}
    .gp-kpi{background:#fffefa!important;border-color:#c9c1b4!important}
    .gp-kpi-title,.gp-kpi-sub{color:#514d45!important}.gp-kpi-value{color:#292821!important}
    .gp-panel-title{color:#075b91!important}.gp-panel-sub,.gp-muted{color:#514d45!important}
    .gp-answer,.gp-chat-bubble,.gp-agent-welcome{background:#f2efe8!important;color:#292821!important;border-color:#c9c1b4!important}
    .gp-answer,.gp-answer *{color:#292821!important;-webkit-text-fill-color:#292821!important}
    .gp-user-bubble{background:#315c7a!important;color:#fff!important}
    .gp-weather-hero{background:linear-gradient(115deg,#f0ede5,#e6e2d8)!important;border-color:#bcb4a7!important}
    .gp-weather-place,.gp-weather-desc,.gp-weather-temp{color:#292821!important}
    .stApp [data-testid='stMarkdownContainer'],.stApp [data-testid='stMarkdownContainer'] p,.stApp [data-testid='stMarkdownContainer'] li{color:#292821!important}
    .stApp [data-testid='stCaptionContainer'],.stApp [data-testid='stCaptionContainer'] *{color:#514d45!important}
    .stApp [data-testid='stSelectbox'] label,.stApp [data-testid='stTextInput'] label,.stApp [data-testid='stRadio'] label{color:#292821!important}
    .stApp [data-baseweb='select'] *, .stApp [data-baseweb='input'] *{color:#292821!important}
    .stApp [data-testid='stTabs'] button{color:#292821!important}
    .stApp [data-testid='stMetricDelta']{color:#514d45!important}
    .stApp .stButton>button{color:#FFFFFF!important}
    .gp-forecast-day{background:#fffefa!important;border-color:#c9c1b4!important;color:#292821!important}
    .gp-forecast-day strong,.gp-forecast-day span,.gp-forecast-day small{color:#292821!important}
    .gp-insight,.gp-tip{color:#292821!important}
    .stTextInput input,.stTextArea textarea{background:#fffefa!important;color:#292821!important;-webkit-text-fill-color:#292821!important;border-color:#bcb4a7!important}
    [data-baseweb='select']>div{background:#fffefa!important;color:#292821!important;border-color:#bcb4a7!important}
    [data-testid='stMetricValue'],[data-testid='stMetricLabel']{color:#292821!important}
    [data-testid='stDataFrame']{background:#fffefa!important;border-color:#c9c1b4!important}
    </style>""", unsafe_allow_html=True)


# ============================================================
# 6. COMMON DATABASE FUNCTIONS
# ============================================================

ALLOWED_TABLES = {
    "cea_energy", "cea_peak", "npp_generation",
    "npp_daily_generation_stations", "npp_daily_generation_units",
    "npp_daily_generation_aggregates", "npp_daily_fuel_generation",
}


def get_db_connection():
    db_path = Path(DATABASE_PATH)
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB database not found: {db_path}")
    return duckdb.connect(str(db_path), read_only=True)


@st.cache_data(ttl=60, show_spinner=False)
def read_table(table_name):
    if table_name not in ALLOWED_TABLES:
        raise ValueError("Table is not allowlisted.")
    con = get_db_connection()
    try:
        return con.execute(f"SELECT * FROM {table_name}").df()
    finally:
        con.close()


def load_dashboard_data():
    result = {}
    for table_name in [
        "cea_energy", "cea_peak",
        "npp_daily_generation_stations", "npp_daily_fuel_generation"
    ]:
        try:
            result[table_name] = read_table(table_name)
        except Exception as exc:
            result[table_name] = pd.DataFrame()
            print(f"Dashboard data error [{table_name}]: {exc}")
    return result


def get_geo_column(df):
    for name in ["geography", "state", "state_name", "record_name"]:
        if name in df.columns:
            return name
    return None


def get_state_records(df):
    if df.empty:
        return df
    if "geography_type" in df.columns:
        return df[df["geography_type"].astype(str).str.lower() == "state_or_ut"].copy()
    return df.copy()


def get_national_record(df):
    if df.empty:
        return None
    if "geography_type" in df.columns:
        matched = df[df["geography_type"].astype(str).str.lower() == "national_total"]
        if not matched.empty:
            return matched.iloc[0].to_dict()
    geo = get_geo_column(df)
    if geo:
        labels = df[geo].astype(str).str.lower()
        matched = df[labels.str.contains(r"all india|national total", regex=True)]
        if not matched.empty:
            return matched.iloc[0].to_dict()
    return None


def latest_value(df, column):
    if df.empty or column not in df.columns:
        return "Unavailable"
    values = df[column].dropna()
    return str(values.max()) if not values.empty else "Unavailable"


def fmt_num(value, suffix=""):
    if value is None or pd.isna(value):
        return "Unavailable"
    try:
        return f"{float(value):,.2f}{suffix}"
    except (ValueError, TypeError):
        return str(value)


def norm_state(value):
    if value is None:
        return ""
    key = re.sub(r"[^a-z0-9]", "", str(value).casefold())
    aliases = {
        "orissa": "odisha", "keralam": "kerala",
        "pondicherry": "puducherry",
        "nctofdelhi": "delhi",
        "nationalcapitalterritoryofdelhi": "delhi",
    }
    return aliases.get(key, key)


# ============================================================
# 7. INDIA MAP
# ============================================================

def ensure_geojson():
    if GEOJSON_PATH.exists():
        return True
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    candidate_urls = [
        "https://raw.githubusercontent.com/AbhinavSwami28/india-official-geojson/main/india-states-simplified.geojson",
    ]
    for url in candidate_urls:
        try:
            response = requests.get(url, timeout=18)
            response.raise_for_status()
            content = response.json()
            if content.get("type") == "FeatureCollection" and content.get("features"):
                GEOJSON_PATH.write_text(json.dumps(content), encoding="utf-8")
                return True
        except Exception as exc:
            print(f"Map asset download failed: {exc}")
    return False


@st.cache_data(ttl=600, show_spinner=False)
def load_geojson():
    if not GEOJSON_PATH.exists():
        return None
    with open(GEOJSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_geojson_name_property(geojson, known_names):
    features = geojson.get("features", [])
    if not features:
        return None
    props = features[0].get("properties", {})
    candidates = ["name", "NAME_1", "ST_NM", "st_nm", "state", "STATE", "State", "NAME", "state_name"]
    for candidate in candidates:
        if candidate in props:
            return candidate
    best_key, best_hits = None, -1
    known = {norm_state(x) for x in known_names}
    for key in props:
        hits = sum(
            1 for feature in features
            if norm_state(feature.get("properties", {}).get(key)) in known
        )
        if hits > best_hits:
            best_key, best_hits = key, hits
    return best_key


def build_india_map(energy_df):
    if not ensure_geojson():
        return None
    try:
        geo = load_geojson()
    except Exception as exc:
        st.warning(f"Could not load India map: {exc}")
        return None
    if not geo:
        return None

    state_df = get_state_records(energy_df)
    geo_col = get_geo_column(state_df)
    metric = "energy_shortage_percentage_current"
    lookup = {}
    known_names = []
    if geo_col and metric in state_df.columns:
        for _, row in state_df.iterrows():
            name = row.get(geo_col)
            if not name:
                continue
            known_names.append(str(name))
            value = pd.to_numeric(row.get(metric), errors="coerce")
            if pd.notna(value):
                lookup[norm_state(name)] = float(value)

    name_prop = get_geojson_name_property(geo, known_names)
    if not name_prop:
        return None

    rows = []
    for feature in geo.get("features", []):
        name = feature.get("properties", {}).get(name_prop)
        if not name:
            continue
        shortage = lookup.get(norm_state(name))
        if shortage is None:
            status = "No report data"
        elif shortage >= 1.0:
            status = "Elevated"
        elif shortage > 0:
            status = "Watch"
        else:
            status = "Normal"
        rows.append({"state": name, "shortage_pct": shortage, "status": status})

    map_df = pd.DataFrame(rows)
    if map_df.empty:
        return None

    fig = px.choropleth(
        map_df,
        geojson=geo,
        locations="state",
        featureidkey=f"properties.{name_prop}",
        color="status",
        hover_name="state",
        hover_data={"shortage_pct": ":.2f", "status": True},
        color_discrete_map={
            "Normal": "#35D17F",
            "Watch": "#FFD34E",
            "Elevated": "#FF4D4D",
            "No report data": "#72869F",
        },
        category_orders={"status": ["Normal", "Watch", "Elevated", "No report data"]},
    )
    fig.update_geos(
        fitbounds="locations", visible=False,
        showcountries=False, showcoastlines=False,
        bgcolor="rgba(0,0,0,0)", projection_type="mercator",
    )
    light = st.session_state.get("ui_theme", "Dark") == "Light"
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#173653" if light else "#EAF4FF",
        legend_title_text="",
        legend=dict(font=dict(size=9), orientation="h", y=-.04, x=.02),
        margin=dict(l=0, r=0, t=0, b=12),
        height=385,
    )
    fig.update_traces(marker_line_color="#D4E8F8", marker_line_width=.55)
    return fig


# ============================================================
# 8. CHARTS
# ============================================================

def build_peak_comparison(peak_df):
    """Horizontal clustered bars: state-wise peak demand and peak met."""
    df = get_state_records(peak_df)
    geo_col = get_geo_column(df)
    required = {"peak_demand_current", "peak_met_current"}
    if df.empty or not geo_col or not required.issubset(df.columns):
        return None
    df = df.dropna(subset=[geo_col, "peak_demand_current", "peak_met_current"]).copy()
    df["peak_demand_current"] = pd.to_numeric(df["peak_demand_current"], errors="coerce")
    df["peak_met_current"] = pd.to_numeric(df["peak_met_current"], errors="coerce")
    df = df.dropna(subset=["peak_demand_current", "peak_met_current"]).sort_values("peak_demand_current", ascending=True)
    if df.empty:
        return None
    states = df[geo_col].astype(str).tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Peak demand", y=states, x=df["peak_demand_current"], orientation="h", marker_color="#20B9F2", offsetgroup="demand", hovertemplate="<b>%{y}</b><br>Peak demand: <b>%{x:,.0f} MW</b><extra></extra>"))
    fig.add_trace(go.Bar(name="Peak met", y=states, x=df["peak_met_current"], orientation="h", marker_color="#F4A340", offsetgroup="met", hovertemplate="<b>%{y}</b><br>Peak met: <b>%{x:,.0f} MW</b><extra></extra>"))
    light = st.session_state.get("ui_theme", "Dark") == "Light"
    fg = "#193653" if light else "#EAF4FF"
    grid = "#B6C9DB" if light else "#24435F"
    fig.update_layout(barmode="group", bargap=.28, bargroupgap=.12, template="plotly_white" if light else "plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=fg, legend_title_text="", margin=dict(l=12,r=18,t=25,b=35), height=max(440, len(states)*30), hovermode="y", legend=dict(orientation="h",y=1.04,x=.02))
    fig.update_xaxes(title_text="Peak demand / peak met (MW)", gridcolor=grid, zerolinecolor=grid, automargin=True, tickfont=dict(color=fg,size=10))
    fig.update_yaxes(title_text="State / UT", gridcolor=grid, automargin=True, tickfont=dict(color=fg,size=10), categoryorder="array", categoryarray=states)
    return fig


def build_station_chart(stations):
    if stations.empty or not {"station_name", "today_actual_mu"}.issubset(stations.columns):
        return None
    df = stations.nlargest(8, "today_actual_mu").copy()
    station_palette = ["#19B8F2", "#8B7CFF", "#21C7A8", "#F5A742", "#F06B91", "#62A7FF", "#B18CFF", "#55C6D8"]
    df["chart_color"] = [station_palette[i % len(station_palette)] for i in range(len(df))]
    fig = px.bar(
        df, x="today_actual_mu", y="station_name", orientation="h",
        color="station_name", color_discrete_sequence=station_palette,
        labels={"today_actual_mu": "Actual generation (MU)", "station_name": "Station"},
    )
    light = st.session_state.get("ui_theme", "Dark") == "Light"
    fg = "#173653" if light else "#EAF4FF"
    grid = "#B6C9DB" if light else "#24435F"
    fig.update_layout(
        template="plotly_white" if light else "plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font_color=fg,
        margin=dict(l=5, r=6, t=5, b=5), height=330,
        yaxis=dict(autorange="reversed", tickfont=dict(color=fg, size=11)), showlegend=False,
    )
    fig.update_xaxes(gridcolor=grid, tickfont=dict(color=fg))
    fig.update_yaxes(gridcolor=grid, tickfont=dict(color=fg))
    return fig


# ============================================================
# 9. VOICE INPUT / OUTPUT
# ============================================================

def transcribe_audio(audio_file, language):
    locale = VOICE_LANGUAGES.get(language)
    if not locale:
        raise ValueError(f"Speech recognition is not configured for {language}.")
    audio_bytes = audio_file.getvalue()
    if not audio_bytes:
        raise ValueError("No audio was recorded.")
    recognizer = sr.Recognizer()
    with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
        audio_data = recognizer.record(source)
    return recognizer.recognize_google(audio_data, language=locale)


def render_voice_input(widget_key, question_key, language, compact=False):
    if language not in VOICE_LANGUAGES:
        st.caption("Voice input is not configured for this language. You can type instead.")
        return
    if not compact:
        st.markdown('<div class="gp-panel-title">🎙️ Speak your question</div>', unsafe_allow_html=True)
    audio_file = st.audio_input(
        "Record a question", sample_rate=16000,
        key=widget_key, label_visibility="collapsed",
    )
    if audio_file is None:
        return
    audio_hash = hashlib.sha256(audio_file.getvalue()).hexdigest()
    hash_key = f"{widget_key}_last_hash"
    if st.session_state.get(hash_key) == audio_hash:
        return
    try:
        with st.spinner("Transcribing speech..."):
            transcript = transcribe_audio(audio_file, language)
        if transcript and transcript.strip():
            st.session_state[question_key] = transcript.strip()
            st.session_state[hash_key] = audio_hash
            st.success("Speech recognised. Review the transcript before sending.")
    except sr.UnknownValueError:
        st.session_state[hash_key] = audio_hash
        st.warning("Speech was not clear enough. Please record again more slowly.")
    except sr.RequestError as exc:
        st.session_state[hash_key] = audio_hash
        st.error("Speech recognition service is unavailable. Check your internet connection.")
        st.caption(str(exc))
    except Exception as exc:
        st.session_state[hash_key] = audio_hash
        st.error(f"Voice input failed: {exc}")


@st.cache_data(show_spinner=False, ttl=3600)
def make_indic_speech_audio(text, language_name):
    """Generate answer audio with the earlier gTTS method."""
    language_codes = {
        "English": "en", "Hindi": "hi", "Kannada": "kn",
        "Bengali": "bn", "Tamil": "ta", "Telugu": "te", "Gujarati": "gu",
        "Malayalam": "ml", "Marathi": "mr", "Punjabi": "pa",
    }
    code = language_codes.get(language_name)
    if not code:
        raise ValueError(f"The previous gTTS speech method does not provide a supported voice for {language_name}. Choose another available speech language.")

    # Remove Markdown decoration while retaining the actual answer and numbers.
    clean_text = str(text)
    clean_text = re.sub(r"```.*?```", " ", clean_text, flags=re.S)
    clean_text = re.sub(r"`([^`]*)`", r"\1", clean_text)
    clean_text = re.sub(r"!\[[^]]*\]\([^)]*\)", " ", clean_text)
    clean_text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", clean_text)
    clean_text = re.sub(r"[#*_>|]", " ", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text).strip()
    if not clean_text:
        raise ValueError("There is no readable answer text to speak.")

    from gtts import gTTS
    audio = io.BytesIO()
    gTTS(text=clean_text, lang=code, slow=False).write_to_fp(audio)
    return audio.getvalue()


def render_speech_player(text, language):
    """Render the previous gTTS audio player with Listen and Stop controls."""
    if not text or not str(text).strip():
        return
    language_name = str(language or "English")
    # Translation service may return an internal model code; resolve it to the UI language name.
    if language_name not in LANGUAGES:
        language_name = next((name for name, code in LANGUAGES.items() if code == language_name), language_name)
    try:
        with st.spinner(f"Preparing {language_name} audio…"):
            audio_bytes = make_indic_speech_audio(str(text), language_name)
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        player = f"""<div style="background:#092443;border:1px solid #17699F;border-radius:12px;padding:10px;font-family:Arial;color:#EAF4FF">
          <audio id="gpIndicAudio" preload="none" src="data:audio/mp3;base64,{audio_b64}"></audio>
          <button id="gpIndicPlay" style="background:#078BC6;color:white;border:0;border-radius:9px;padding:9px 14px;font-weight:700;cursor:pointer">🔊 Listen to answer</button>
          <button id="gpIndicStop" style="background:#304967;color:white;border:0;border-radius:9px;padding:9px 14px;margin-left:6px;cursor:pointer">Stop</button>
          <span id="gpIndicStatus" style="font-size:12px;margin-left:8px">Audio ready · {html.escape(language_name)}</span>
        </div><script>
          const a=document.getElementById('gpIndicAudio');
          document.getElementById('gpIndicPlay').onclick=()=>{{a.play().then(()=>document.getElementById('gpIndicStatus').innerText='Playing {html.escape(language_name)} audio').catch(()=>document.getElementById('gpIndicStatus').innerText='Playback blocked by browser; press play again.');}};
          document.getElementById('gpIndicStop').onclick=()=>{{a.pause();a.currentTime=0;document.getElementById('gpIndicStatus').innerText='Stopped';}};
          a.onended=()=>document.getElementById('gpIndicStatus').innerText='Finished';
        </script>"""
        components.html(player, height=65)
    except Exception as exc:
        st.warning(f"Audio could not be generated for {language_name}. Check internet access and the gTTS installation. Details: {exc}")


# ============================================================
# 10. TRANSLATION AND AGENT RESPONSE
# ============================================================

def execute_query(question, language, response_key):
    if not question or not question.strip():
        st.warning("Please type or speak a question first.")
        return
    if not IDENTITY_READY:
        st.warning("Enable browser cookies to use the Agent with persistent guest history.")
        return
    if CURRENT_USER is None and ACCOUNT_SERVICE.guest_queries_remaining(
        CURRENT_GUEST_ID
    ) <= 0:
        st.warning("Your four free guest queries have been used. Register or log in in Settings to continue.")
        return
    try:
        service = GridPulseTranslationService()
        with st.spinner("GridPulse is translating and analysing your question..."):
            response = asyncio.run(service.ask(question.strip(), language))
        st.session_state[response_key] = response
        st.session_state[f"{response_key}_question"] = question.strip()
        try:
            ACCOUNT_SERVICE.record_interaction(
                question=question.strip(),
                response=response,
                user_id=CURRENT_USER["user_id"] if CURRENT_USER else None,
                guest_id=CURRENT_GUEST_ID if CURRENT_USER is None else None,
                interaction_id=str(uuid4()),
            )
        except AccountError as error:
            st.error(f"The Agent response completed, but history could not be saved: {error}")
    except Exception as exc:
        st.error(f"GridPulse query failed: {exc}")


def display_agent_response(response):
    if not isinstance(response, dict):
        return
    if response.get("success"):
        st.markdown('<div class="gp-analysis-head">🟢 &nbsp; Analysis complete</div>', unsafe_allow_html=True)
        # Surface the real reporting periods so monthly CEA values are not mistaken for today's live data.
        try:
            freshness = load_dashboard_data()
            cea_energy_period = latest_value(freshness.get("cea_energy", pd.DataFrame()), "reporting_month")
            cea_peak_period = latest_value(freshness.get("cea_peak", pd.DataFrame()), "reporting_month")
            npp_daily_period = latest_value(freshness.get("npp_daily_generation_stations", pd.DataFrame()), "reporting_date")
            st.caption(f"Data coverage: CEA energy {cea_energy_period} · CEA peak {cea_peak_period} · NPP daily generation {npp_daily_period}. These are latest published report dates, not live readings.")
        except Exception:
            pass
    else:
        st.error(response.get("message", "The query could not be completed."))
    translated = str(response.get("translated_answer") or "")
    english_source = str(response.get("answer") or "")
    # Detect incomplete placeholder tokens (including the malformed <ID1-MU seen in the screenshot).
    placeholder_pattern = re.compile(r"<\s*ID[^\s>]*>?|\b(?:IDT\d*|\d*DT\d*|XPH\d+X)\b", re.IGNORECASE)
    translation_is_corrupt = bool(placeholder_pattern.search(translated))
    if translated and not translation_is_corrupt:
        answer = translated
        speech_language = response.get("language") or st.session_state.global_language
    else:
        answer = english_source or translated
        speech_language = "English" if english_source else (response.get("language") or st.session_state.global_language)
        if translation_is_corrupt:
            st.warning("The translated answer contained an incomplete data placeholder. Showing the original English answer to protect the reported numbers.")
    answer = placeholder_pattern.sub("", str(answer))
    answer = re.sub(r"[ \t]{2,}", " ", answer).strip()
    if answer:
        st.markdown('<div class="gp-answer">' + html.escape(answer) + '</div>', unsafe_allow_html=True)
        render_speech_player(answer, speech_language)
    agent_data = response.get("agent_response")
    if not isinstance(agent_data, dict):
        return
    with st.expander("View actual retrieved data and source provenance"):
        for item in agent_data.get("results", []):
            if not isinstance(item, dict) or not item.get("success"):
                continue
            data = item.get("data", {})
            if not isinstance(data, dict):
                continue
            rows = data.get("results", [])
            if isinstance(rows, list) and rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            source = data.get("source", {})
            if isinstance(source, dict):
                url = source.get("source_download_url")
                if url:
                    st.markdown(f"[Open official source report]({url})")
                if source.get("retrieved_at_utc"):
                    st.caption("Retrieved: " + str(source["retrieved_at_utc"]))


def render_agent_panel(question_key, response_key, compact=False):
    with st.container(border=True):
        remaining_queries = None
        if not IDENTITY_READY:
            st.warning("Enable browser cookies to use the Agent and save its history.")
        elif CURRENT_USER is None:
            remaining_queries = ACCOUNT_SERVICE.guest_queries_remaining(
                CURRENT_GUEST_ID
            )
            st.info(
                f"{remaining_queries} free "
                f"{'query' if remaining_queries == 1 else 'queries'} remaining."
            )
            if remaining_queries == 0:
                st.warning(
                    "Your four free guest queries are complete. Register or log in "
                    "to continue using the GridPulse Agent."
                )
                if st.button(
                    "Open account settings",
                    key=f"{question_key}_account_prompt",
                ):
                    st.session_state["_pending_navigation"] = "Settings"
                    st.rerun()
        else:
            st.caption(f"Signed in as {CURRENT_USER['email']}. Agent history is saved to your account.")
        header_cols = st.columns([4, 1])
        with header_cols[0]:
            st.markdown('<div class="gp-panel-title">🤖 GridPulse Agent</div>', unsafe_allow_html=True)
        with header_cols[1]:
            st.markdown('<span class="gp-online">● ONLINE</span>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="gp-robot-wrap">{ROBOT_SVG}<div class="gp-robot-caption">Hello! I am GridPulse.<br>Ask me about India\'s electricity data.</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            "<div class='gp-agent-welcome'>I can help explore India&#39;s electricity demand, supply, shortages, generation and power stations using published reports. Ask me a question or choose a suggestion below.</div>",
            unsafe_allow_html=True,
        )
        st.caption("Suggested questions · tap to ask")
        language = st.session_state.global_language
        localized_suggestions = {
            "English": ["Which state has the highest peak demand?", "Which states have the highest energy shortage?", "Show daily generation by fuel type."],
            "Hindi": ["किस राज्य की अधिकतम बिजली मांग सबसे ज्यादा है?", "किन राज्यों में बिजली की सबसे ज्यादा कमी है?", "ईंधन के प्रकार के अनुसार दैनिक बिजली उत्पादन दिखाएं।"],
            "Kannada": ["ಯಾವ ರಾಜ್ಯದಲ್ಲಿ ಗರಿಷ್ಠ ವಿದ್ಯುತ್ ಬೇಡಿಕೆ ಹೆಚ್ಚು?", "ಯಾವ ರಾಜ್ಯಗಳಲ್ಲಿ ವಿದ್ಯುತ್ ಕೊರತೆ ಹೆಚ್ಚು?", "ಇಂಧನದ ಪ್ರಕಾರ ದೈನಂದಿನ ವಿದ್ಯುತ್ ಉತ್ಪಾದನೆ ತೋರಿಸಿ."],
            "Odia": ["କେଉଁ ରାଜ୍ୟର ସର୍ବାଧିକ ବିଦ୍ୟୁତ୍ ଚାହିଦା ଅଧିକ?", "କେଉଁ ରାଜ୍ୟରେ ବିଦ୍ୟୁତ୍ ଅଭାବ ଅଧିକ?", "ଇନ୍ଧନ ପ୍ରକାର ଅନୁସାରେ ଦୈନିକ ଉତ୍ପାଦନ ଦେଖାନ୍ତୁ।"],
            "Bengali": ["কোন রাজ্যে সর্বোচ্চ বিদ্যুতের চাহিদা সবচেয়ে বেশি?", "কোন রাজ্যগুলিতে বিদ্যুতের ঘাটতি সবচেয়ে বেশি?", "জ্বালানির ধরন অনুযায়ী দৈনিক উৎপাদন দেখান।"],
            "Tamil": ["எந்த மாநிலத்தில் உச்ச மின்சாரத் தேவை அதிகம்?", "எந்த மாநிலங்களில் மின்சாரப் பற்றாக்குறை அதிகம்?", "எரிபொருள் வகை வாரியான தினசரி மின் உற்பத்தியைக் காட்டவும்."],
            "Telugu": ["ఏ రాష్ట్రంలో గరిష్ట విద్యుత్ డిమాండ్ ఎక్కువ?", "ఏ రాష్ట్రాల్లో విద్యుత్ కొరత ఎక్కువ?", "ఇంధన రకం ప్రకారం రోజువారీ విద్యుత్ ఉత్పత్తిని చూపండి."],
            "Gujarati": ["કયા રાજ્યમાં વીજળીની મહત્તમ માંગ સૌથી વધુ છે?", "કયા રાજ્યોમાં વીજળીની અછત સૌથી વધુ છે?", "બળતણના પ્રકાર પ્રમાણે દૈનિક વીજ ઉત્પાદન બતાવો."],
            "Marathi": ["कोणत्या राज्याची कमाल वीज मागणी सर्वाधिक आहे?", "कोणत्या राज्यांमध्ये विजेची कमतरता सर्वाधिक आहे?", "इंधन प्रकारानुसार दैनिक वीज निर्मिती दाखवा."],
            "Malayalam": ["ഏത് സംസ്ഥാനത്താണ് പരമാവധി വൈദ്യുതി ആവശ്യം ഏറ്റവും കൂടുതലുള്ളത്?", "ഏത് സംസ്ഥാനങ്ങളിലാണ് വൈദ്യുതി ക്ഷാമം കൂടുതലുള്ളത്?", "ഇന്ധന തരം അനുസരിച്ചുള്ള ദൈനംദിന വൈദ്യുതി ഉൽപ്പാദനം കാണിക്കുക."],
            "Punjabi": ["ਕਿਹੜੇ ਰਾਜ ਵਿੱਚ ਬਿਜਲੀ ਦੀ ਸਭ ਤੋਂ ਵੱਧ ਮੰਗ ਹੈ?", "ਕਿਹੜੇ ਰਾਜਾਂ ਵਿੱਚ ਬਿਜਲੀ ਦੀ ਕਮੀ ਸਭ ਤੋਂ ਵੱਧ ਹੈ?", "ਈਂਧਨ ਦੀ ਕਿਸਮ ਅਨੁਸਾਰ ਰੋਜ਼ਾਨਾ ਬਿਜਲੀ ਉਤਪਾਦਨ ਦਿਖਾਓ."],
            "Assamese": ["কোনখন ৰাজ্যত সৰ্বাধিক বিদ্যুতৰ চাহিদা আছে?", "কোনবোৰ ৰাজ্যত বিদ্যুতৰ অভাৱ বেছি?", "ইন্ধনৰ প্ৰকাৰ অনুসৰি দৈনিক উৎপাদন দেখুৱাওক।"],
        }
        suggestions = localized_suggestions.get(language, ["Which state has the highest peak demand?", "Which states have the highest energy shortage?", "Show daily generation by fuel type."])
        for idx, prompt in enumerate(suggestions):
            if st.button(prompt, key=f"{question_key}_prompt_{idx}", use_container_width=True):
                st.session_state[question_key] = prompt
        render_voice_input(
            widget_key=f"{question_key}_audio",
            question_key=question_key,
            language=st.session_state.global_language,
            compact=True,
        )
        with st.form(f"{question_key}_form", clear_on_submit=False):
            question = st.text_input(
                "Ask GridPulse", key=question_key,
                placeholder="Type your question...", label_visibility="collapsed",
            )
            submitted = st.form_submit_button(
                "➤  Send to GridPulse",
                use_container_width=True,
                disabled=not IDENTITY_READY or remaining_queries == 0,
            )
        if submitted:
            execute_query(question, st.session_state.global_language, response_key)
        response = st.session_state.get(response_key)
        if response:
            st.divider()
            last_question = st.session_state.get(f"{response_key}_question", "")
            if last_question:
                st.markdown(f'<div class="gp-user-bubble">{html.escape(last_question)}</div>', unsafe_allow_html=True)
            display_agent_response(response)


# ============================================================
# 11. KPI CARD
# ============================================================

def render_kpi(title, value, icon, subtitle, red=False):
    card_class = "gp-kpi gp-kpi-red" if red else "gp-kpi"
    st.markdown(
        f"""
        <div class="{card_class}">
          <div class="gp-kpi-top">
            <span class="gp-kpi-title">{html.escape(str(title))}</span>
            <span class="gp-kpi-icon">{html.escape(str(icon))}</span>
          </div>
          <div class="gp-kpi-value">{html.escape(str(value))}</div>
          <div class="gp-kpi-sub">{html.escape(str(subtitle))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# 12. DASHBOARD HOME - REFERENCE COMPOSITION
# ============================================================

def show_dashboard():
    data = load_dashboard_data()
    energy = data["cea_energy"]
    peak = data["cea_peak"]
    stations = data["npp_daily_generation_stations"]
    fuel = data["npp_daily_fuel_generation"]

    national_energy = get_national_record(energy)
    national_peak = get_national_record(peak)

    st.markdown(
        """
        <div class="gp-hero">
          <h1>Welcome to <span class="gp-cyan">GridPulse</span></h1>
          <p>India's Advanced Electricity Analytics &amp; Forecasting Platform</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    energy_period = latest_value(energy, "reporting_month")
    peak_period = latest_value(peak, "reporting_month")
    daily_period = latest_value(stations, "reporting_date")
    st.caption(
        f"CEA energy report: {energy_period}  |  CEA peak report: {peak_period}  |  NPP daily report: {daily_period}"
    )

    # Four compact metric cards, all sourced from national CEA rows.
    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        render_kpi("Energy Demand", fmt_num(national_energy.get("energy_requirement_current") if national_energy else None, " MU"), "⚡", "CEA published report")
    with c2:
        render_kpi("Energy Supplied", fmt_num(national_energy.get("energy_supplied_current") if national_energy else None, " MU"), "♜", "CEA published report")
    with c3:
        render_kpi("Energy Not Supplied", fmt_num(national_energy.get("energy_not_supplied_current") if national_energy else None, " MU"), "⚠", "CEA published report", red=True)
    with c4:
        render_kpi("Peak Demand", fmt_num(national_peak.get("peak_demand_current") if national_peak else None, " MW"), "◷", "CEA published report", red=False)

    st.caption("Published report figures; not continuous real-time grid telemetry.")

    # Give the map and state comparison the full dashboard width.
    map_col, trend_col = st.columns([0.88, 1.72], gap="large")

    with map_col:
        with st.container(border=True):
            st.markdown('<div class="gp-panel-title">📍 India\'s Electricity Map</div>', unsafe_allow_html=True)
            st.markdown('<div class="gp-panel-sub">State-wise grid health from CEA energy shortage reports</div>', unsafe_allow_html=True)
            map_figure = build_india_map(energy)
            if map_figure is not None:
                st.plotly_chart(map_figure, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("Map boundary file or matching state records are unavailable.")
            st.markdown('<div class="gp-muted">🟢 Normal &nbsp; 🟡 Watch &nbsp; 🔴 Elevated &nbsp; ⚪ No report data</div>', unsafe_allow_html=True)

    with trend_col:
        with st.container(border=True):
            st.markdown('<div class="gp-panel-title">📊 Demand vs Supply Comparison</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="gp-panel-sub">State-wise peak demand vs peak met • {peak_period}</div>', unsafe_allow_html=True)
            fig = build_peak_comparison(peak)
            if fig is not None:
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.info("State-level peak comparison data is unavailable.")

    st.markdown("### GridPulse Agent · Ask in your language")
    render_agent_panel("home_question", "home_response", compact=True)

    # Two balanced rows prevent the dashboard cards from becoming cramped.
    forecast_col, insight_col = st.columns([1, 1], gap="large")

    with forecast_col:
        with st.container(border=True):
            st.markdown(
                '<div class="gp-panel-title">📈 ML Generation Forecast</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="gp-panel-sub">National generation · next 7 reported days</div>',
                unsafe_allow_html=True,
            )

            forecast_file = ROOT / "reports" / "forecast_results.json"

            if forecast_file.exists():
                try:
                    with open(forecast_file, "r", encoding="utf-8") as f:
                        forecast_report = json.load(f)

                    forecast_rows = forecast_report.get("forecast", [])
                    history_end = forecast_report.get("historical_data", {}).get("end_date", "N/A")
                    best_model = forecast_report.get("best_model", "N/A")

                    if forecast_rows:
                        mini_forecast = pd.DataFrame(forecast_rows)
                        mini_forecast["reporting_date"] = pd.to_datetime(
                            mini_forecast["reporting_date"], errors="coerce"
                        )
                        mini_forecast = mini_forecast.dropna(subset=["reporting_date"])

                        if not mini_forecast.empty:
                            first = mini_forecast.iloc[0]
                            st.metric(
                                "First forecast",
                                f"{float(first['predicted_national_generation_mu']):,.0f} MU",
                                help=str(first["reporting_date"].date()),
                            )

                            mini_fig = px.line(
                                mini_forecast,
                                x="reporting_date",
                                y="predicted_national_generation_mu",
                                markers=True,
                                color_discrete_sequence=["#12B8F2"],
                            )
                            mini_fig.update_layout(
                                template="plotly_dark",
                                paper_bgcolor="rgba(0,0,0,0)",
                                plot_bgcolor="rgba(0,0,0,0)",
                                font_color="#EAF4FF",
                                height=145,
                                margin=dict(l=4, r=4, t=8, b=4),
                                xaxis_title=None,
                                yaxis_title="MU",
                                showlegend=False,
                            )
                            mini_fig.update_xaxes(showgrid=False)
                            mini_fig.update_yaxes(gridcolor="rgba(100,160,210,.14)")
                            st.plotly_chart(
                                mini_fig,
                                use_container_width=True,
                                config={"displayModeBar": False},
                            )
                            st.caption(
                                f"{best_model} · Historical data through {history_end}"
                            )

                            if mini_forecast["reporting_date"].max().date() <= pd.Timestamp.now().date():
                                st.caption(
                                    "This saved forecast is historical. Refresh NPP reports before using it as a current forecast."
                                )
                        else:
                            st.info("Forecast dates could not be read.")
                    else:
                        st.info("No forecast values are present in the report.")

                except Exception as exc:
                    st.error(f"Forecast file could not be read: {exc}")
            else:
                st.markdown(
                    '<div class="gp-chat-bubble">The historical generation forecasting experiment has not been run yet. No future values are fabricated.</div>',
                    unsafe_allow_html=True,
                )
                st.caption("Seasonal Naive · Linear Regression · Random Forest")

    with insight_col:
        with st.container(border=True):
            st.markdown('<div class="gp-panel-title">💡 Key Insights</div>', unsafe_allow_html=True)
            s_peak = get_state_records(peak)
            s_energy = get_state_records(energy)
            geo_peak = get_geo_column(s_peak)
            geo_energy = get_geo_column(s_energy)
            if not s_peak.empty and geo_peak and "peak_demand_current" in s_peak.columns:
                idx = s_peak["peak_demand_current"].idxmax()
                row = s_peak.loc[idx]
                st.markdown(f'<div class="gp-insight">🟢 Highest state peak demand: <b>{html.escape(str(row[geo_peak]))}</b> — {fmt_num(row["peak_demand_current"])} MW.</div>', unsafe_allow_html=True)
            if not s_energy.empty and geo_energy and "energy_shortage_percentage_current" in s_energy.columns:
                vals = pd.to_numeric(s_energy["energy_shortage_percentage_current"], errors="coerce")
                if vals.notna().any():
                    row = s_energy.loc[vals.idxmax()]
                    st.markdown(f'<div class="gp-insight">🟡 Highest state energy shortage: <b>{html.escape(str(row[geo_energy]))}</b> — {fmt_num(row["energy_shortage_percentage_current"])}%.</div>', unsafe_allow_html=True)
            st.caption("Insights are derived from loaded CEA records.")

    tips_col, weather_col = st.columns([1, 1], gap="large")
    with tips_col:
        with st.container(border=True):
            st.markdown('<div class="gp-panel-title">🌱 Energy Conservation Tips</div>', unsafe_allow_html=True)
            tips = [
                "Reduce AC usage during peak hours.",
                "Use energy-efficient appliances.",
                "Switch off appliances when not in use.",
                "Prefer LED lighting and efficient motors.",
            ]
            for tip in tips:
                st.markdown(f'<div class="gp-tip">🟢 {html.escape(tip)}</div>', unsafe_allow_html=True)
            st.caption("General conservation guidance.")

    with weather_col:
        with st.container(border=True):
            st.markdown('<div class="gp-panel-title">🌦️ Weather Impact on Electricity</div>', unsafe_allow_html=True)
            st.markdown('<div class="gp-panel-sub">Weather conditions and possible grid effects · Bengaluru sample location</div>', unsafe_allow_html=True)
            render_weather_impact_card()

    st.divider()
    st.markdown('<div class="gp-panel-title">⚡ Top Generating Stations</div>', unsafe_allow_html=True)
    station_fig = build_station_chart(stations)
    if station_fig is not None:
        st.plotly_chart(station_fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.info("NPP daily station data is unavailable.")

    if not fuel.empty and "today_actual_mu" in fuel.columns:
        weeks = available_week_ranges(fuel, "reporting_date")
        if weeks:
            st.markdown('<div class="gp-panel-title">Daily Generation by Fuel</div>', unsafe_allow_html=True)
            selected_week = st.selectbox(
                "NPP reporting week",
                weeks,
                format_func=lambda item: item[0],
                key="dashboard_fuel_week",
            )
            fuel_rows = weekly_fuel_generation(fuel, selected_week[1], selected_week[2])
            if fuel_rows.empty:
                st.info("No fuel-category generation records are available for this week.")
            else:
                st.caption(f"Fuel-wise generation reported during {selected_week[0]} (MU).")
            # Plotly has no native 3D pie trace, so stack darker, slightly
            # lower pie layers beneath the bright top face to create an
            # extruded 3D-style pie while keeping real hover values.
            if not fuel_rows.empty:
                fuel_palette = ["#19B8F2", "#8B7CFF", "#21C7A8", "#F5A742", "#F06B91", "#62A7FF", "#B18CFF", "#55C6D8"]
                labels = fuel_rows["fuel_category"].astype(str).tolist()
                values = fuel_rows["today_actual_mu"].astype(float).tolist()

                def shade_hex(hex_color, factor=0.52):
                    raw = hex_color.lstrip("#")
                    rgb = [int(raw[i:i+2], 16) for i in (0, 2, 4)]
                    return "#" + "".join(f"{int(channel * factor):02X}" for channel in rgb)

                top_colors = [fuel_palette[i % len(fuel_palette)] for i in range(len(labels))]
                side_colors = [shade_hex(color) for color in top_colors]
                fuel_fig = go.Figure()
                for y0 in (0.015, 0.045, 0.075):
                    fuel_fig.add_trace(go.Pie(
                        labels=labels, values=values, sort=False, direction="clockwise",
                        rotation=18, hole=0, domain={"x": [0.04, 0.76], "y": [y0, y0 + 0.80]},
                        marker={"colors": side_colors, "line": {"color": "rgba(4,18,35,.95)", "width": 1}},
                        textinfo="none", showlegend=False, hoverinfo="skip",
                    ))
                fuel_fig.add_trace(go.Pie(
                    labels=labels, values=values, sort=False, direction="clockwise",
                    rotation=18, hole=0, domain={"x": [0.04, 0.76], "y": [0.12, 0.92]},
                    marker={"colors": top_colors, "line": {"color": "#07182B", "width": 2}},
                    textposition="inside", textinfo="percent+label",
                    hovertemplate="<b>%{label}</b><br>Generation: <b>%{value:,.2f} MU</b><br>Share: %{percent}<extra></extra>",
                    showlegend=True,
                ))
                fuel_light = st.session_state.get("ui_theme", "Dark") == "Light"
                fuel_fig.update_layout(
                    template="plotly_white" if fuel_light else "plotly_dark",
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#173653" if fuel_light else "#EAF4FF", height=460,
                    legend_title_text="Fuel type", legend=dict(font=dict(size=12)),
                    margin=dict(l=12, r=18, t=18, b=12),
                )
                st.plotly_chart(fuel_fig, use_container_width=True, config={"displayModeBar": False})


# ============================================================
# 14. GRIDPULSE AGENT PAGE
# ============================================================

def show_agent():
    st.markdown('<div class="gp-hero"><h1>Ask <span class="gp-cyan">GridPulse Agent</span></h1><p>Ask questions backed by official electricity reports and MCP tools.</p></div>', unsafe_allow_html=True)
    render_agent_panel("agent_question", "agent_response", compact=False)


# ============================================================
# 15. DISCOVERY PAGE
# ============================================================

def show_discovery():
    st.markdown('<div class="gp-hero"><h1>Dataset <span class="gp-cyan">Discovery</span></h1><p>Discover public electricity datasets or inspect a dataset you already have.</p></div>', unsafe_allow_html=True)
    tab_public, tab_upload = st.tabs(["Discover public datasets", "Upload my dataset"])
    with tab_public:
        question = st.text_input("Describe the dataset you need", placeholder="Example: daily power station generation datasets", key="discovery_public_question")
        if st.button("🔎 Discover Datasets", use_container_width=True):
            if not question.strip():
                st.warning("Enter a discovery question.")
            else:
                try:
                    from discovery.knn_discovery import GridPulseDiscovery
                    discovery = GridPulseDiscovery()
                    result = discovery.discover(question, top_k=7)
                    st.subheader("Discovery results")
                    st.json(result)
                except Exception as exc:
                    st.error(f"Discovery failed: {exc}")
    with tab_upload:
        st.markdown("#### Inspect your own dataset")
        st.caption("Upload CSV or Excel. GridPulse will profile its structure locally; it will not silently add your file to the project's official datasets.")
        user_file = st.file_uploader("Choose a dataset", type=["csv", "xlsx", "xls"], key="discovery_user_dataset")
        if user_file is not None:
            try:
                if user_file.name.lower().endswith(".csv"):
                    user_df = pd.read_csv(user_file)
                else:
                    user_df = pd.read_excel(user_file)
                if user_df.empty:
                    st.warning("The uploaded dataset is empty.")
                else:
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Rows", f"{len(user_df):,}")
                    m2.metric("Columns", f"{len(user_df.columns):,}")
                    m3.metric("Duplicate rows", f"{int(user_df.duplicated().sum()):,}")
                    st.markdown("##### Dataset preview")
                    st.dataframe(user_df.head(100), use_container_width=True, hide_index=True)
                    profile = pd.DataFrame({"Column": user_df.columns.astype(str), "Data type": [str(x) for x in user_df.dtypes], "Missing values": [int(x) for x in user_df.isna().sum()], "Unique values": [int(user_df[c].nunique(dropna=True)) for c in user_df.columns]})
                    st.markdown("##### Column profile")
                    st.dataframe(profile, use_container_width=True, hide_index=True)
                    numeric = user_df.select_dtypes(include="number")
                    if not numeric.empty:
                        st.markdown("##### Numeric summary")
                        st.dataframe(numeric.describe().T, use_container_width=True)
                    st.success("Dataset inspected successfully. Review the column profile before using it in an ML workflow.")
                    st.download_button("Download inspection profile", profile.to_csv(index=False).encode("utf-8"), file_name="gridpulse_dataset_profile.csv", mime="text/csv")
            except Exception as exc:
                st.error(f"Could not inspect this dataset: {exc}")


# ============================================================
# 16. EXECUTION PAGE
# ============================================================

def show_execution():
    st.markdown(
        """
        <div class="gp-hero">
          <h1>Execution <span class="gp-cyan">&amp; ML Analytics</span></h1>
          <p>Generation estimation, chronological model evaluation and national generation forecasting.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------
    # CROSS-SECTIONAL PLANT GENERATION ESTIMATION
    # --------------------------------------------------------
    st.markdown("## Plant Generation Estimation")
    eval_path = ROOT / "reports" / "generation_model_evaluation.json"

    if eval_path.exists():
        try:
            with open(eval_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            st.warning(
                "This is a cross-sectional plant-level estimation experiment. "
                "It is not a time-series forecast."
            )
            st.json(report)
        except Exception as exc:
            st.error(f"Could not load generation estimation report: {exc}")
    else:
        st.info("Generation estimation report is not available.")

    st.divider()

    # --------------------------------------------------------
    # NATIONAL DAILY GENERATION FORECASTING
    # --------------------------------------------------------
    st.markdown("## National Daily Generation Forecast")
    st.caption(
        "NPP Daily Generation Report (DGR17) · Target: national total generation · Unit: MU"
    )

    forecast_path = ROOT / "reports" / "forecast_results.json"
    forecast_csv_path = ROOT / "reports" / "forecast_next_7_days.csv"

    if not forecast_path.exists():
        st.info(
            "Forecast results are not available. Run "
            "execution/forecast_npp_generation.py first."
        )
        return

    try:
        with open(forecast_path, "r", encoding="utf-8") as f:
            forecast_report = json.load(f)

        if forecast_report.get("status") != "completed":
            st.warning("The forecasting experiment has not completed successfully.")
            return

        historical = forecast_report.get("historical_data", {})
        evaluation = forecast_report.get("evaluation", {})
        metrics = evaluation.get("metrics", {})
        best_model = forecast_report.get("best_model", "Not available")
        forecast_rows = forecast_report.get("forecast", [])
        test_predictions = evaluation.get("test_predictions", [])

        # Dataset summary
        st.markdown("### Historical Dataset")
        data_cols = st.columns(3)
        data_cols[0].metric(
            "Daily observations", historical.get("observations", "N/A")
        )
        data_cols[1].metric(
            "First report", historical.get("start_date", "N/A")
        )
        data_cols[2].metric(
            "Latest report", historical.get("end_date", "N/A")
        )
        st.caption("Source: National Power Portal (NPP), DGR17 published reports.")

        st.divider()

        # Model metrics
        st.markdown("### Model Performance Comparison")
        if metrics:
            comparison_rows = []
            for model_name, values in metrics.items():
                comparison_rows.append({
                    "Model": model_name,
                    "MAE (MU)": values.get("mae_mu"),
                    "RMSE (MU)": values.get("rmse_mu"),
                    "MAPE (%)": values.get("mape_percent"),
                })
            comparison_df = pd.DataFrame(comparison_rows)

            if best_model in metrics:
                best = metrics[best_model]
                metric_cols = st.columns(4)
                metric_cols[0].metric("Selected model", best_model)
                st.markdown("<style>[data-testid='stMetricLabel']{font-size:.78rem!important}[data-testid='stMetricValue']{font-size:1.15rem!important}</style>", unsafe_allow_html=True)
                metric_cols[1].metric("MAE", f"{best.get('mae_mu', 0):,.2f} MU")
                metric_cols[2].metric("RMSE", f"{best.get('rmse_mu', 0):,.2f} MU")
                metric_cols[3].metric("MAPE", f"{best.get('mape_percent', 0):,.2f}%")

            st.dataframe(
                comparison_df,
                use_container_width=True,
                hide_index=True,
            )

            comparison_fig = px.bar(
                comparison_df,
                x="Model",
                y="MAE (MU)",
                color="Model",
                text="MAE (MU)",
                title="Chronological Test Error · Lower is Better",
                color_discrete_sequence=["#12B8F2", "#F5A623", "#8B7CFF"],
            )
            comparison_fig.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#EAF4FF",
                showlegend=False,
                margin=dict(l=12, r=12, t=52, b=12),
            )
            comparison_fig.update_traces(
                texttemplate="%{text:.2f}",
                textposition="outside",
            )
            st.plotly_chart(
                comparison_fig,
                use_container_width=True,
                config={"displayModeBar": False},
            )
        else:
            st.warning("Model evaluation metrics are missing from the forecast report.")

        st.divider()

        # Actual vs predicted on held-out chronological dates
        st.markdown("### Actual vs Predicted · Test Period")
        if test_predictions:
            test_df = pd.DataFrame(test_predictions)
            if {"model", "reporting_date", "actual_mu", "predicted_mu"}.issubset(test_df.columns):
                best_test = test_df[test_df["model"] == best_model].copy()
                if not best_test.empty:
                    best_test["reporting_date"] = pd.to_datetime(
                        best_test["reporting_date"], errors="coerce"
                    )
                    best_test = best_test.dropna(subset=["reporting_date"])
                    plot_df = best_test[
                        ["reporting_date", "actual_mu", "predicted_mu"]
                    ].melt(
                        id_vars="reporting_date",
                        var_name="Series",
                        value_name="Generation (MU)",
                    )
                    plot_df["Series"] = plot_df["Series"].replace({
                        "actual_mu": "Actual Generation",
                        "predicted_mu": "Predicted Generation",
                    })
                    actual_fig = px.line(
                        plot_df,
                        x="reporting_date",
                        y="Generation (MU)",
                        color="Series",
                        markers=True,
                        color_discrete_map={
                            "Actual Generation": "#12B8F2",
                            "Predicted Generation": "#F5A623",
                        },
                    )
                    actual_fig.update_layout(
                        template="plotly_dark",
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        font_color="#EAF4FF",
                        xaxis_title="Reporting date",
                        yaxis_title="Generation (MU)",
                        margin=dict(l=12, r=12, t=18, b=12),
                    )
                    st.plotly_chart(
                        actual_fig,
                        use_container_width=True,
                        config={"displayModeBar": False},
                    )
                    st.caption(
                        f"Chronological holdout: {evaluation.get('test_start_date', 'N/A')} "
                        f"to {evaluation.get('test_end_date', 'N/A')} · "
                        f"{evaluation.get('test_observations', len(best_test))} test observations. "
                        "Predictions are one-day-ahead, using previously observed actual values."
                    )
                else:
                    st.info("Test predictions for the selected model are unavailable.")
            else:
                st.warning("The test-prediction records do not contain the expected fields.")
        else:
            st.info("Test-period predictions are not included in the report.")

        st.divider()

        # Seven-day recursive forecast
        st.markdown("### Seven-Day National Generation Forecast")
        if forecast_rows:
            future_df = pd.DataFrame(forecast_rows)
            future_df["reporting_date"] = pd.to_datetime(
                future_df["reporting_date"], errors="coerce"
            )
            future_df = future_df.dropna(subset=["reporting_date"])

            if not future_df.empty:
                cutoff = pd.to_datetime(historical.get("end_date"), errors="coerce")
                today = pd.Timestamp.now().normalize()
                first_date = future_df["reporting_date"].min()
                last_date = future_df["reporting_date"].max()

                if pd.notna(cutoff) and first_date <= today:
                    st.warning(
                        "This saved forecast includes dates that have already started or passed. "
                        f"It was generated from historical reports ending {cutoff:%d %b %Y}. "
                        "Refresh the historical NPP reports before presenting it as a current forecast."
                    )
                else:
                    st.success("The forecast dates are ahead of the current date.")

                future_fig = px.line(
                    future_df,
                    x="reporting_date",
                    y="predicted_national_generation_mu",
                    markers=True,
                    color_discrete_sequence=["#12B8F2"],
                )
                future_fig.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#EAF4FF",
                    xaxis_title="Forecast date",
                    yaxis_title="Predicted generation (MU)",
                    margin=dict(l=12, r=12, t=18, b=12),
                )
                st.plotly_chart(
                    future_fig,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )

                display_df = future_df.copy()
                display_df["reporting_date"] = display_df["reporting_date"].dt.strftime("%d %b %Y")
                display_df = display_df.rename(columns={
                    "reporting_date": "Forecast date",
                    "predicted_national_generation_mu": "Predicted generation (MU)",
                    "forecast_step": "Forecast day",
                })
                st.dataframe(display_df, use_container_width=True, hide_index=True)

                if forecast_csv_path.exists():
                    st.download_button(
                        "Download seven-day forecast CSV",
                        data=forecast_csv_path.read_bytes(),
                        file_name="gridpulse_national_generation_forecast.csv",
                        mime="text/csv",
                    )
            else:
                st.warning("Forecast rows could not be parsed.")
        else:
            st.warning("Seven-day forecast values are missing from the report.")

        st.divider()

        # Method and limitations
        st.markdown("### Experiment Method and Limitations")
        method_cols = st.columns(3)
        method_cols[0].write(f"**Evaluation:** {evaluation.get('method', 'Not specified')}")
        method_cols[1].write(f"**Test observations:** {evaluation.get('test_observations', 'N/A')}")
        method_cols[2].write(
            f"**Test dates:** {evaluation.get('test_start_date', 'N/A')} – "
            f"{evaluation.get('test_end_date', 'N/A')}"
        )

        for limitation in forecast_report.get("limitations", []):
            st.markdown(f"- {limitation}")

        st.caption(
            "Published NPP reports are not continuous real-time grid telemetry. "
            "Forecasts are experimental national generation estimates, not operational grid predictions."
        )

    except Exception as exc:
        st.error(f"Could not display forecasting results: {exc}")

# ============================================================
# 17. WEATHER PAGE
# ============================================================

# One representative city for every Indian State and Union Territory.
INDIA_WEATHER_LOCATIONS = {
    "Andhra Pradesh": {"city": "Amaravati", "lat": 16.5062, "lon": 80.6480},
    "Arunachal Pradesh": {"city": "Itanagar", "lat": 27.0844, "lon": 93.6053},
    "Assam": {"city": "Dispur", "lat": 26.1433, "lon": 91.7898},
    "Bihar": {"city": "Patna", "lat": 25.5941, "lon": 85.1376},
    "Chhattisgarh": {"city": "Raipur", "lat": 21.2514, "lon": 81.6296},
    "Goa": {"city": "Panaji", "lat": 15.4909, "lon": 73.8278},
    "Gujarat": {"city": "Gandhinagar", "lat": 23.2156, "lon": 72.6369},
    "Haryana": {"city": "Chandigarh", "lat": 30.7333, "lon": 76.7794},
    "Himachal Pradesh": {"city": "Shimla", "lat": 31.1048, "lon": 77.1734},
    "Jharkhand": {"city": "Ranchi", "lat": 23.3441, "lon": 85.3096},
    "Karnataka": {"city": "Bengaluru", "lat": 12.9716, "lon": 77.5946},
    "Kerala": {"city": "Thiruvananthapuram", "lat": 8.5241, "lon": 76.9366},
    "Madhya Pradesh": {"city": "Bhopal", "lat": 23.2599, "lon": 77.4126},
    "Maharashtra": {"city": "Mumbai", "lat": 19.0760, "lon": 72.8777},
    "Manipur": {"city": "Imphal", "lat": 24.8170, "lon": 93.9368},
    "Meghalaya": {"city": "Shillong", "lat": 25.5788, "lon": 91.8933},
    "Mizoram": {"city": "Aizawl", "lat": 23.7271, "lon": 92.7176},
    "Nagaland": {"city": "Kohima", "lat": 25.6751, "lon": 94.1086},
    "Odisha": {"city": "Bhubaneswar", "lat": 20.2961, "lon": 85.8245},
    "Punjab": {"city": "Chandigarh", "lat": 30.7333, "lon": 76.7794},
    "Rajasthan": {"city": "Jaipur", "lat": 26.9124, "lon": 75.7873},
    "Sikkim": {"city": "Gangtok", "lat": 27.3389, "lon": 88.6065},
    "Tamil Nadu": {"city": "Chennai", "lat": 13.0827, "lon": 80.2707},
    "Telangana": {"city": "Hyderabad", "lat": 17.3850, "lon": 78.4867},
    "Tripura": {"city": "Agartala", "lat": 23.8315, "lon": 91.2868},
    "Uttar Pradesh": {"city": "Lucknow", "lat": 26.8467, "lon": 80.9462},
    "Uttarakhand": {"city": "Dehradun", "lat": 30.3165, "lon": 78.0322},
    "West Bengal": {"city": "Kolkata", "lat": 22.5726, "lon": 88.3639},
    "Andaman and Nicobar Islands": {"city": "Port Blair", "lat": 11.6234, "lon": 92.7265},
    "Chandigarh (UT)": {"city": "Chandigarh", "lat": 30.7333, "lon": 76.7794},
    "Dadra and Nagar Haveli and Daman and Diu": {"city": "Daman", "lat": 20.3974, "lon": 72.8328},
    "Delhi (NCT)": {"city": "New Delhi", "lat": 28.6139, "lon": 77.2090},
    "Jammu and Kashmir": {"city": "Srinagar", "lat": 34.0837, "lon": 74.7973},
    "Ladakh": {"city": "Leh", "lat": 34.1526, "lon": 77.5771},
    "Lakshadweep": {"city": "Kavaratti", "lat": 10.5667, "lon": 72.6417},
    "Puducherry": {"city": "Puducherry", "lat": 11.9416, "lon": 79.8083},
}


@st.cache_data(ttl=60 * 60, show_spinner=False)
def search_weather_locations(query):
    """Search worldwide Open-Meteo geocoding, then restrict results to India."""
    response = request_weather(
        "https://geocoding-api.open-meteo.com/v1/search",
        {"name": query, "count": 30, "language": "en", "format": "json"},
    )
    try:
        payload = response.json()
    except ValueError as error:
        raise ValueError("Open-Meteo location search returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise ValueError("Open-Meteo location search returned an invalid response.")
    results = payload.get("results", []) or []
    if not isinstance(results, list):
        raise ValueError("Open-Meteo location search returned invalid results.")
    india = [
        item
        for item in results
        if isinstance(item, dict) and item.get("country_code") == "IN"
    ]
    # Keep city/town/village and administrative places, de-duplicated by coordinates.
    unique, seen = [], set()
    for item in india:
        if not isinstance(item, dict):
            continue
        try:
            latitude = float(item["latitude"])
            longitude = float(item["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            continue
        item["latitude"] = latitude
        item["longitude"] = longitude
        key = (round(latitude, 3), round(longitude, 3))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


@st.cache_data(ttl=20 * 60, show_spinner=False)
def get_weather_payload(latitude, longitude):
    return fetch_weather(latitude, longitude, forecast_days=5)


def weather_number(current, field):
    value = current.get(field)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def weather_condition(current):
    condition_text = current.get("condition_text")
    if isinstance(condition_text, str) and condition_text.strip():
        return condition_text.strip(), "🌡️"
    raw_code = current.get("weather_code")
    try:
        code = int(raw_code) if raw_code is not None else None
    except (TypeError, ValueError):
        code = None
    return weather_description(code) if code is not None else (None, None)


def weather_description(code):
    if code == 0: return "Clear sky", "☀️"
    if code in (1, 2): return "Partly cloudy", "🌤️"
    if code == 3: return "Overcast", "☁️"
    if code in (45, 48): return "Fog", "🌫️"
    if code in (51, 53, 55, 56, 57): return "Drizzle", "🌦️"
    if code in (61, 63, 65, 66, 67, 80, 81, 82): return "Rain", "🌧️"
    if code in (71, 73, 75, 77, 85, 86): return "Snow", "❄️"
    if code in (95, 96, 99): return "Thunderstorm", "⛈️"
    return "Conditions unavailable", "🌡️"


def render_weather_impact_card():
    """Show weather context and cautious electricity-impact guidance, not a demand prediction."""
    try:
        payload = get_weather_payload(12.9716, 77.5946)
        current = payload.get("current", {})
        if not current:
            st.info("Weather impact context is temporarily unavailable.")
            return
        temp = weather_number(current, "temperature_2m")
        humidity = weather_number(current, "relative_humidity_2m")
        rain = weather_number(current, "precipitation")
        available_metrics = [
            ("Temperature", f"{temp:.1f}°C") if temp is not None else None,
            ("Humidity", f"{humidity:.0f}%") if humidity is not None else None,
            ("Rainfall", f"{rain:.1f} mm") if rain is not None else None,
        ]
        available_metrics = [metric for metric in available_metrics if metric]
        if available_metrics:
            metric_columns = st.columns(len(available_metrics))
            for column, (label, value) in zip(metric_columns, available_metrics):
                column.metric(label, value)
        effects = []
        if temp is not None and temp >= 32:
            effects.append("High temperature may increase cooling and air-conditioning demand.")
        elif temp is not None and temp <= 18:
            effects.append("Cooler conditions may shift household and commercial electricity-use patterns.")
        elif temp is not None:
            effects.append("Temperature is moderate; no strong heat-related demand pressure is indicated by this simple rule.")
        if humidity is not None and humidity >= 75:
            effects.append("High humidity can make conditions feel hotter and may increase cooling use.")
        if rain is not None and rain >= 5:
            effects.append("Rain may reduce rooftop-solar output temporarily; cloud and rainfall effects vary by location.")
        elif rain is not None:
            effects.append("No substantial current rainfall is reported; solar output still depends on cloud cover and sunlight.")
        if effects:
            st.markdown("<div class='gp-insight'>⚡ " + "</div><div class='gp-insight'>🌧️ ".join(html.escape(x) for x in effects) + "</div>", unsafe_allow_html=True)
        else:
            st.info("The provider returned no numeric current conditions for impact context.")
        st.caption(
            "Based on current Open-Meteo conditions only — not a trained or "
            "validated electricity-demand prediction."
        )
        if st.button("View weather forecast", key="dashboard_view_weather", use_container_width=True):
            st.session_state["_pending_navigation"] = "Weather Insights"
            st.rerun()
    except requests.RequestException as exc:
        st.info(weather_request_error(exc))
    except Exception as exc:
        # Do not expose Streamlit widget/session-state internals in the dashboard.
        st.info("Weather impact details are temporarily unavailable. The dashboard's other published electricity data remains available.")


def render_weather_card(compact=False, key_prefix="weather"):
    """Choose an Indian State/UT first, then search and select a city or district within it."""
    st.markdown("### Select a state and area")
    state_names = list(INDIA_WEATHER_LOCATIONS.keys())
    state = st.selectbox("State / Union Territory", state_names, index=state_names.index("Karnataka") if "Karnataka" in state_names else 0, key=f"{key_prefix}_state")
    default_city = INDIA_WEATHER_LOCATIONS[state]["city"]
    area_col, find_col = st.columns([4, 1])
    with area_col:
        area_query = st.text_input("City / district / area", value=default_city, key=f"{key_prefix}_area", placeholder="Enter a city, district or town")
    with find_col:
        st.write("")
        find_clicked = st.button("Find area", key=f"{key_prefix}_find_area", use_container_width=True)
    result_key = f"{key_prefix}_area_matches"
    if find_clicked:
        if not area_query.strip():
            st.warning("Enter a city, district or town in the selected State/UT.")
        else:
            try:
                matches = search_weather_locations(f"{area_query.strip()}, {state}")
                state_norm = re.sub(r"[^a-z]", "", state.lower().replace("(ut)", ""))
                filtered = [m for m in matches if state_norm in re.sub(r"[^a-z]", "", str(m.get("admin1", "")).lower()) or re.sub(r"[^a-z]", "", str(m.get("admin2", "")).lower()) == state_norm]
                st.session_state[result_key] = filtered or matches
                if not (filtered or matches):
                    st.warning("No matching area found. Try the district headquarters or a nearby city.")
            except requests.RequestException as exc:
                st.error("Location search unavailable. " + weather_request_error(exc))
            except ValueError as exc:
                st.error(f"Location search returned invalid data: {exc}")
    matches = st.session_state.get(result_key, [])
    selected = None
    if matches:
        labels = [", ".join(str(part) for part in [m.get("name"), m.get("admin2"), m.get("admin1"), "India"] if part) for m in matches]
        choice = st.selectbox("Matching areas", labels, key=f"{key_prefix}_area_choice")
        selected = matches[labels.index(choice)]
    else:
        fallback = INDIA_WEATHER_LOCATIONS[state]
        selected = {"name": fallback["city"], "admin1": state, "country": "India", "latitude": fallback["lat"], "longitude": fallback["lon"]}
        st.caption(f"Default representative location: {fallback['city']}. Search above to select another area in {state}.")
    try:
        payload = get_weather_payload(float(selected["latitude"]), float(selected["longitude"]))
        current, daily = payload.get("current", {}), payload.get("daily", {})
        if not current:
            st.info("Weather data is temporarily unavailable for this location.")
            return
        temperature = weather_number(current, "temperature_2m")
        feels_like = weather_number(current, "apparent_temperature")
        humidity = weather_number(current, "relative_humidity_2m")
        rainfall = weather_number(current, "precipitation")
        wind_speed = weather_number(current, "wind_speed_10m")
        desc, icon = weather_condition(current)
        place = ", ".join(str(part) for part in [selected.get("name"), selected.get("admin1") or state, "India"] if part)
        hero_content = f'<div class="gp-weather-place">{html.escape(place)}</div>'
        if temperature is not None:
            hero_content += f'<div class="gp-weather-temp">{temperature:.1f}°C</div>'
        st.markdown("#### Current conditions")
        description_parts = []
        if desc:
            description_parts.append(desc)
        if feels_like is not None:
            description_parts.append(f"Feels like {feels_like:.1f}°C")
        if description_parts:
            hero_content += (
                '<div class="gp-weather-desc">'
                + html.escape(" · ".join(description_parts))
                + "</div>"
            )
        icon_markup = (
            f'<div class="gp-weather-icon">{icon}</div>' if icon else ""
        )
        st.markdown(
            f'<div class="gp-weather-hero"><div>{hero_content}</div>{icon_markup}</div>',
            unsafe_allow_html=True,
        )
        available_metrics = [
            ("Humidity", f"{humidity:.0f}%") if humidity is not None else None,
            ("Rainfall", f"{rainfall:.1f} mm") if rainfall is not None else None,
            ("Wind", f"{wind_speed:.1f} km/h") if wind_speed is not None else None,
            ("Feels like", f"{feels_like:.1f}°C") if feels_like is not None else None,
        ]
        available_metrics = [metric for metric in available_metrics if metric]
        if available_metrics:
            metric_columns = st.columns(len(available_metrics), gap="medium")
            for column, (label, value) in zip(metric_columns, available_metrics):
                column.metric(label, value)
        temp = temperature
        rain = rainfall
        impacts=[]
        if temp is not None and temp>=32: impacts.append("High temperature may increase air-conditioning and cooling demand, especially during afternoon peak hours.")
        elif temp is not None and temp<=18: impacts.append("Cooler temperatures may reduce cooling demand; local heating and appliance patterns can still affect consumption.")
        elif temp is not None: impacts.append("Temperature is moderate; no strong heat-related demand pressure is indicated by this simple rule.")
        if humidity is not None and humidity>=75: impacts.append("High humidity can increase perceived heat and may extend cooling use.")
        if rain is not None and rain>=2: impacts.append("Rain and cloud cover can temporarily reduce rooftop-solar generation; the actual effect depends on cloud thickness and sunlight.")
        elif rain is not None: impacts.append("Little current rainfall is reported. Solar generation still depends on cloud cover and daylight, not rainfall alone.")
        if impacts:
            st.markdown("#### ⚡ What this weather could mean for electricity")
            for impact in impacts: st.info(impact)
        provider = payload.get("provider", "Weather provider")
        observed_at = payload.get("observation_time")
        observation_note = (
            f" Observation time: {observed_at}."
            if observed_at
            else ""
        )
        st.caption(
            f"Current conditions from {provider}.{observation_note} "
            "The outlook below is forecast data, not historical observations. "
            "Weather relationships shown here are indicative, not a trained "
            "local electricity-demand forecast or measured grid impact."
        )
        if daily.get("time"):
            with st.expander(f"View {len(daily['time'])}-day weather outlook"):
                st.caption("Forecast data; not historical observations.")
                dates = daily["time"]
                forecast_columns = {"Date": dates}
                for source_column, label in [
                    ("temperature_2m_min", "Min °C"),
                    ("temperature_2m_max", "Max °C"),
                    ("precipitation_probability_max", "Rain chance %"),
                    ("precipitation_sum", "Rainfall mm"),
                ]:
                    values = daily.get(source_column)
                    if isinstance(values, list) and len(values) == len(dates):
                        forecast_columns[label] = values
                st.dataframe(
                    pd.DataFrame(forecast_columns),
                    use_container_width=True,
                    hide_index=True,
                )
    except requests.RequestException as exc:
        st.warning(weather_request_error(exc))
    except Exception as exc:
        st.warning(f"Weather data could not be displayed: {exc}")


def show_weather():
    st.markdown('<div class="gp-hero"><h1>Weather <span class="gp-cyan">Insights</span></h1><p>Explore current Open-Meteo conditions and forecasts for cities, towns and districts across India.</p></div>', unsafe_allow_html=True)
    render_weather_card(compact=False, key_prefix="weather_page")


# ============================================================
# 18. ENERGY ADVISOR PAGE
# ============================================================

def read_energy_upload(uploaded):
    name = uploaded.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded), "CSV"
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded), "Excel"
    raise ValueError("Upload CSV or Excel data for the consumption table analysis.")


def extract_uploaded_bill(uploaded):
    content = uploaded.getvalue()
    fingerprint = hashlib.sha256(
        uploaded.name.casefold().encode("utf-8") + b"\0" + content
    ).hexdigest()
    active_key = "_energy_advisor_bill_fingerprint"
    previous_fingerprint = st.session_state.get(active_key)
    if previous_fingerprint and previous_fingerprint != fingerprint:
        st.session_state.pop(
            f"_energy_advisor_bill_{previous_fingerprint}",
            None,
        )
    st.session_state[active_key] = fingerprint

    cache_key = f"_energy_advisor_bill_{fingerprint}"
    if cache_key not in st.session_state:
        with st.spinner("Reading bill text and checking for scanned pages..."):
            st.session_state[cache_key] = extract_electricity_bill(
                content,
                uploaded.name,
            )
    return st.session_state[cache_key], fingerprint


def show_bill_review(uploaded):
    extraction, fingerprint = extract_uploaded_bill(uploaded)
    st.success(
        f"Bill text extracted · {extraction['source_type']} · "
        f"{extraction['page_count']} page(s)"
    )
    if extraction["ocr_used"]:
        confidence = extraction["ocr_confidence"]
        if confidence is None or confidence < 60:
            st.warning(
                "OCR confidence is low or unavailable. Verify every extracted "
                "value against the uploaded bill before confirming."
            )
        else:
            st.info(
                f"Local OCR mean word confidence: {confidence:.1f}%. "
                "Please still verify each field."
            )
    else:
        st.info(
            "Selectable PDF text was used. Review every field; missing values "
            "are left blank rather than inferred."
        )

    with st.expander("Review extracted source text"):
        st.text(extraction["text"])

    form_key = f"energy_bill_review_{fingerprint[:16]}"
    with st.form(form_key):
        reviewed_values = {}
        for group, field_names in BILL_FIELD_GROUPS.items():
            with st.container(border=True):
                st.markdown(f"#### {group}")
                columns = st.columns(2)
                for index, field_name in enumerate(field_names):
                    with columns[index % 2]:
                        detected = extraction["fields"].get(field_name) or ""
                        reviewed_values[field_name] = st.text_input(
                            BILL_FIELD_LABELS[field_name],
                            value=detected,
                            placeholder="Not detected — enter only if shown on the bill",
                            key=f"{form_key}_{field_name}",
                        )
        confirmed_review = st.checkbox(
            "I checked these fields against the bill and corrected any errors.",
            key=f"{form_key}_confirmed",
        )
        submitted = st.form_submit_button("Confirm bill details")

    if not submitted:
        st.caption(
            "No bill summary is shown until you review and confirm the extracted fields."
        )
        return
    if not confirmed_review:
        st.warning("Review the fields and check the confirmation box before continuing.")
        return

    errors, warnings = validate_bill_fields(reviewed_values)
    for field_name, message in errors.items():
        st.error(f"{BILL_FIELD_LABELS[field_name]}: {message}")
    for warning in warnings:
        st.warning(warning)
    if errors:
        return

    if not any(
        reviewed_values.get(field_name, "").strip()
        for field_name in ("units_consumed", "total_payable")
    ):
        st.error(
            "Units consumed or total payable is required for a bill summary. "
            "No missing value has been estimated."
        )
        return

    st.markdown("#### Confirmed bill details")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Field": BILL_FIELD_LABELS[field_name],
                    "Value": (
                        reviewed_values.get(field_name, "").strip()
                        or "Blank — not detected or entered"
                    ),
                }
                for field_names in BILL_FIELD_GROUPS.values()
                for field_name in field_names
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "Displayed values come from the bill or your corrections. GridPulse "
        "does not infer missing readings, charges, or dates."
    )


def show_energy_advisor():
    st.markdown('<div class="gp-hero"><h1>Personalised <span class="gp-cyan">Energy Advisor</span></h1><p>Upload household electricity data and review the extracted information.</p></div>', unsafe_allow_html=True)
    uploaded = st.file_uploader(
        "Upload consumption data or an electricity bill",
        type=["csv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg"],
        help=(
            "CSV and Excel support the existing consumption analysis. "
            "PDFs and bill images are read locally; scanned pages use Tesseract OCR."
        ),
    )
    if uploaded is None:
        st.info(
            "Supported formats: CSV, Excel, PDF, JPG and PNG. Bill fields are "
            "reviewed before they are used; missing values are not estimated."
        )
        return
    try:
        if uploaded.name.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
            show_bill_review(uploaded)
            return

        df, source_type = read_energy_upload(uploaded)
        st.success(f"File read successfully · {source_type}")
        st.markdown("#### Extracted data preview")
        st.dataframe(df.head(100), use_container_width=True, hide_index=True)
        st.caption(f"{len(df):,} extracted rows · {len(df.columns):,} columns. Please verify extracted PDF/OCR values before relying on them.")
        if "Extracted text" in df.columns or len(df.columns) < 2:
            st.warning("Text was extracted, but a usable consumption table was not detected. Please upload a structured CSV or Excel sheet for analysis.")
            return
        st.info("Next step: identify the date and consumption columns. No recommendations are calculated until the data structure and units are confirmed.")
        col_a, col_b = st.columns(2)
        with col_a:
            date_col = st.selectbox("Date column", ["(not available)"] + list(df.columns), key="advisor_date_col")
        with col_b:
            value_col = st.selectbox("Consumption column", ["(not available)"] + list(df.columns), key="advisor_value_col")
        if date_col != "(not available)" and value_col != "(not available)" and date_col != value_col:
            if st.button("Validate selected columns", key="advisor_validate"):
                dates = pd.to_datetime(df[date_col], errors="coerce")
                values = pd.to_numeric(df[value_col].astype(str).str.replace(",", "", regex=False), errors="coerce")
                valid = dates.notna() & values.notna() & values.ge(0)
                if valid.sum() < 2:
                    st.error("Not enough valid date and non-negative numeric consumption rows were found.")
                else:
                    clean = pd.DataFrame({"Date": dates[valid], "Consumption": values[valid]}).sort_values("Date")
                    st.success(f"Validated {len(clean)} rows. Total recorded consumption: {clean['Consumption'].sum():,.2f} (units as supplied in your file).")
                    fig = px.line(clean, x="Date", y="Consumption", markers=True, title="Your recorded electricity consumption")
                    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#EAF4FF")
                    st.plotly_chart(fig, use_container_width=True)
                    st.caption("The file's units and coverage period are user-supplied; GridPulse does not infer missing units or billing assumptions.")
    except Exception as exc:
        st.error(f"Could not process this upload: {exc}")


# ============================================================
# 20. SETTINGS PAGE
# ============================================================

def show_settings():
    render_settings(
        ACCOUNT_SERVICE,
        COOKIE_CONTROLLER,
        CURRENT_USER,
        CURRENT_GUEST_ID,
        str(SESSION_TOKEN) if SESSION_TOKEN else None,
        COOKIE_SECURE,
        IDENTITY_READY,
    )


def show_history():
    flash = st.session_state.pop("history_flash", None)
    if flash:
        st.success(flash)
    render_history(
        ACCOUNT_SERVICE, CURRENT_USER, CURRENT_GUEST_ID, IDENTITY_READY
    )


# ============================================================
# 21. ABOUT PAGE
# ============================================================

def show_about():
    st.markdown(
        '<div class="gp-hero"><h1>About <span class="gp-cyan">GridPulse India</span></h1>'
        "<p>Public-data intelligence for understanding India’s electricity system.</p></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "GridPulse India brings published electricity reports, data discovery and "
        "analysis together in one application. It helps users find, interpret and "
        "explore power-sector information that is otherwise spread across report "
        "portals and technical datasets."
    )
    purpose_col, objective_col = st.columns(2, gap="large")
    with purpose_col:
        with st.container(border=True):
            st.markdown("### 🎯 Purpose")
            st.write(
                "Make public electricity information easier to discover and use "
                "for students, researchers and other interested users."
            )
    with objective_col:
        with st.container(border=True):
            st.markdown("### ⚡ The problem it addresses")
            st.write(
                "Official reports can be difficult to locate and compare. GridPulse "
                "organizes these datasets and presents their published values with "
                "their reporting periods and provenance."
            )
    st.markdown("## Three application levels")
    discovery_col, translation_col, execution_col = st.columns(3, gap="medium")
    level_cards = [
        (
            discovery_col,
            "⌕ Discovery",
            "Ranks relevant datasets using TF-IDF text features and a "
            "nearest-neighbor search.",
        ),
        (
            translation_col,
            "✦ Translation",
            "Classifies supported electricity question intents with a "
            "TF-IDF / LinearSVC model and provides the existing multilingual "
            "question-and-answer flow.",
        ),
        (
            execution_col,
            "▥ Execution",
            "Runs data queries, visualizations and forecasting workflows over "
            "integrated electricity datasets.",
        ),
    ]
    for column, heading, description in level_cards:
        with column:
            with st.container(border=True):
                st.markdown(f"### {heading}")
                st.write(description)

    st.markdown("## How the levels work together")
    with st.container(border=True):
        st.write(
            "A user’s question is translated when needed and classified by the "
            "Agent. MCP exposes the dataset-discovery and registered electricity "
            "query tools; the Agent uses those tools to select relevant data and "
            "return structured results. The interface then presents the answer "
            "and its available source details."
        )

    sources_col, methods_col = st.columns(2, gap="large")
    with sources_col:
        with st.container(border=True):
            st.markdown("### 🏛️ Public electricity data sources")
            st.markdown(
                "- Central Electricity Authority (CEA)\n"
                "- National Power Portal (NPP), including published daily and monthly reports\n"
                "- Vidyut PRAVAH public dashboard (current/previous-day reference; no data is stored locally)"
            )
            st.caption(
                "Published report data is not continuous real-time grid telemetry. "
                "A documented historical Vidyut PRAVAH API or bulk download was "
                "not verified. Weather context is fetched separately from the "
                "configured weather provider."
            )
    with methods_col:
        with st.container(border=True):
            st.markdown("### 🧠 Implemented ML techniques")
            st.markdown(
                "- TF-IDF with nearest-neighbor retrieval for dataset discovery\n"
                "- TF-IDF features with a multi-label LinearSVC classifier for Agent intents\n"
                "- Random Forest regression in the NPP generation forecasting workflow"
            )

    st.markdown("## What users can do")
    capability_col, capability_col2 = st.columns(2, gap="large")
    with capability_col:
        with st.container(border=True):
            st.markdown("### 📊 Explore")
            st.write(
                "Review state-level CEA energy and peak indicators, inspect NPP "
                "generation by fuel or station, and use the existing date/week "
                "selection on generation charts."
            )
    with capability_col2:
        with st.container(border=True):
            st.markdown("### 💬 Ask and analyze")
            st.write(
                "Discover datasets, ask the multilingual GridPulse Agent, inspect "
                "weather context for selected Indian locations, and use the Energy "
                "Advisor and forecasting workflows."
            )

    with st.container(border=True):
        st.markdown("### 🧰 Technologies")
        st.write(
            "Python · Streamlit · pandas · DuckDB · Plotly · scikit-learn · "
            "FastAPI · FastMCP · SQLite · Argon2"
        )
    with st.container(border=True):
        st.markdown("### 👥 Project team and institution")
        st.markdown(
            "| Team member | USN |\n"
            "|---|---|\n"
            "| Chiranjeevi Chiranth L | 1DT24CD010 |\n"
            "| Samarth A N | 1DT25CD406 |\n"
            "| Yashika Mohanty | 1DT25CD408 |"
        )
        st.caption(
            "Department: Computer Science and Engineering (Data Science) · "
            "Dayananda Sagar Academy of Technology and Management. "
            "The README lists the project guide as “To be updated.”"
        )


# ============================================================
# 22. TOP HEADER - SEARCH, LANGUAGE AND PROFILE
# ============================================================

header_search, header_language, header_profile = st.columns([7, 1.75, .58], vertical_alignment="center")

with header_search:
    with st.form("global_search_form", border=False):
        search_col, send_col = st.columns([8, .7])
        with search_col:
            global_question = st.text_input(
                "Global search", placeholder="✦  Ask anything about India’s electricity data...",
                label_visibility="collapsed",
            )
        with send_col:
            search_submitted = st.form_submit_button("➤", use_container_width=True)
        if search_submitted and global_question.strip():
            st.session_state.agent_question = global_question.strip()
            st.session_state["_pending_navigation"] = "GridPulse Agent"
            st.rerun()

with header_language:
    # Streamlit updates this key automatically. Do not reassign it below.
    st.selectbox(
        "Language", options=list(LANGUAGES.keys()),
        key="global_language", label_visibility="collapsed",
    )

with header_profile:
    st.markdown('<div class="gp-profile">Y</div>', unsafe_allow_html=True)

st.markdown("<hr style='border-color:#16416A;margin:8px 0 13px;'>", unsafe_allow_html=True)


# ============================================================
# 23. SIDEBAR - BRANDED NAVIGATION
# ============================================================

st.sidebar.markdown(
    f"""
    <div class="gp-brand">
      <div class="gp-brand-lockup">
        <span class="gp-logo-svg">{LOGO_SVG}</span>
        <div class="gp-brand-copy">
          <div class="gp-brand-name">GRIDPULSE</div>
          <div class="gp-brand-country">INDIA</div>
        </div>
      </div>
      <div class="gp-brand-sub">India's Electricity<br>Intelligence Platform</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Apply deferred navigation before the sidebar radio widget binds its session-state key.
_pending_page = st.session_state.pop("_pending_navigation", None)
if st.session_state.get("current_page") == "Reports":
    st.session_state["current_page"] = "Dashboard"
if (
    st.session_state.get("current_page") == "Project Data Laboratory"
    and not DATA_LAB_ENABLED
):
    st.session_state["current_page"] = "Dashboard"
if _pending_page in {
    "Dashboard",
    "Discovery",
    "Execution",
    "GridPulse Agent",
    "History",
    "Weather Insights",
    "Energy Advisor",
    "Settings",
    "About",
} or (_pending_page == "Project Data Laboratory" and DATA_LAB_ENABLED):
    st.session_state["current_page"] = _pending_page

NAV_ITEMS = {
    "Dashboard": "⌂  Dashboard",
    "Discovery": "⌕  Discovery",
    "Execution": "▥  Execution",
    "GridPulse Agent": "✦  Ask GridPulse Agent",
    "History": "◷  History",
    "Weather Insights": "☼  Weather Insights",
    "Energy Advisor": "♧  Energy Advisor",
    "Settings": "⚙  Settings",
    "About": "ⓘ  About",
}
if DATA_LAB_ENABLED:
    NAV_ITEMS["Project Data Laboratory"] = "▤  Project Data Laboratory"

page = st.sidebar.radio(
    "Navigation",
    options=list(NAV_ITEMS.keys()),
    format_func=lambda name: NAV_ITEMS[name],
    key="current_page",
    label_visibility="collapsed",
)

if not IDENTITY_READY:
    st.sidebar.caption("Enable browser cookies to use Agent accounts and history.")
elif CURRENT_USER:
    st.sidebar.success(f"Signed in · {CURRENT_USER['full_name']}")
else:
    st.sidebar.caption(
        f"Guest Agent queries remaining: "
        f"{ACCOUNT_SERVICE.guest_queries_remaining(CURRENT_GUEST_ID)}"
    )

st.sidebar.markdown(
    """
    <div class="gp-sidebar-footer">
      <div class="gp-sidebar-motto">
        Smart Insights.<br>
        Stable Power.<br>
        A Brighter India.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Report API health separately. The in-process MCP Agent does not require
# this FastAPI status endpoint to query the integrated DuckDB database.
try:
    health = requests.get(f"{API_URL}/health", timeout=2)
    health.raise_for_status()
    st.sidebar.success("FastAPI backend online")
except requests.RequestException:
    st.sidebar.caption("FastAPI API offline · in-app Agent uses MCP directly")

st.sidebar.caption("GridPulse India · ML Project")


# ============================================================
# 24. PAGE ROUTING
# ============================================================

if page == "Dashboard":
    show_dashboard()
elif page == "Discovery":
    show_discovery()
elif page == "Execution":
    show_execution()
elif page == "GridPulse Agent":
    show_agent()
elif page == "History":
    show_history()
elif page == "Weather Insights":
    show_weather()
elif page == "Energy Advisor":
    show_energy_advisor()
elif page == "Settings":
    show_settings()
elif page == "About":
    show_about()
elif page == "Project Data Laboratory":
    render_project_data_lab(ROOT, Path(DATABASE_PATH))
