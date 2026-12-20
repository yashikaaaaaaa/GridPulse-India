
import asyncio
import sys
from pathlib import Path

import streamlit as st

# ============================================================
# 1. PROJECT PATHS AND IMPORTS
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from translation.translation_service import GridPulseTranslationService
from translation.language_config import LANGUAGES


# ============================================================
# 2. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="GridPulse India | Translation",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ============================================================
# 3. GRIDPULSE THEME
# ============================================================

st.markdown("""
<style>

.stApp {
    background:
        radial-gradient(circle at 85% 5%, #102B4C 0%, transparent 35%),
        linear-gradient(135deg, #030F22 0%, #06162D 55%, #071A34 100%);
    color: #F2F8FF;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #06152B, #030D1C);
    border-right: 1px solid #163653;
}

[data-testid="stSidebar"] * {
    color: #E8F4FF;
}

.main .block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1450px;
}

h1, h2, h3 {
    color: #F2F8FF !important;
}

p, label, span {
    color: #D4E2F2;
}

.gp-brand {
    font-size: 30px;
    font-weight: 900;
    letter-spacing: 1px;
    color: #FFFFFF;
}

.gp-brand span {
    color: #14C8FF;
}

.gp-subtitle {
    color: #91A9C3;
    font-size: 13px;
    letter-spacing: 2px;
    margin-top: -5px;
}

.gp-header {
    background: linear-gradient(110deg, #0B2442, #0A1B33);
    border: 1px solid #174365;
    border-radius: 16px;
    padding: 25px 28px;
    margin-bottom: 22px;
}

.gp-header h2 {
    margin: 0;
    font-size: 25px;
}

.gp-header p {
    color: #9BB4CF;
    margin-top: 8px;
    margin-bottom: 0;
}

.gp-card {
    background: linear-gradient(145deg, #102B49, #091D36);
    border: 1px solid #1B4265;
    border-radius: 14px;
    padding: 20px;
    margin-bottom: 15px;
}

.gp-card-title {
    color: #14C8FF;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 1.5px;
    margin-bottom: 12px;
}

.gp-muted {
    color: #91A9C3;
    font-size: 13px;
}

.gp-status {
    display: inline-block;
    background: #103A4C;
    color: #36D5FF;
    padding: 6px 12px;
    border-radius: 20px;
    font-size: 12px;
    font-weight: 700;
}

.gp-result {
    background: #091D35;
    border: 1px solid #194465;
    border-left: 4px solid #14C8FF;
    border-radius: 10px;
    padding: 20px;
    line-height: 1.8;
    white-space: pre-wrap;
    color: #F0F6FF;
}

div.stButton > button {
    background: linear-gradient(90deg, #087FB5, #14C8FF);
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    font-weight: 800;
    padding: 12px 25px;
    min-height: 45px;
    width: 100%;
}

div.stButton > button:hover {
    background: linear-gradient(90deg, #14A8E0, #46D9FF);
    color: #FFFFFF;
    border: none;
}

.stTextArea textarea,
.stTextInput input {
    background: #081B32 !important;
    color: #FFFFFF !important;
    border: 1px solid #245071 !important;
    border-radius: 10px !important;
}

.stSelectbox div[data-baseweb="select"] > div {
    background: #081B32;
    border-color: #245071;
    color: white;
}

hr {
    border-color: #1B3B59;
}

</style>
""", unsafe_allow_html=True)


# ============================================================
# 4. SESSION STATE
# ============================================================

if "translation_result" not in st.session_state:
    st.session_state.translation_result = None

if "translation_service" not in st.session_state:
    st.session_state.translation_service = None

if "last_question" not in st.session_state:
    st.session_state.last_question = ""

if "last_language" not in st.session_state:
    st.session_state.last_language = "English"


# ============================================================
# 5. SIDEBAR
# ============================================================

with st.sidebar:

    st.markdown(
        '<div class="gp-brand">GRID<span>PULSE</span></div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="gp-subtitle">INDIA POWER INTELLIGENCE</div>',
        unsafe_allow_html=True
    )

    st.markdown("---")

    st.markdown("### NAVIGATION")

    st.markdown("🏠 Dashboard")
    st.markdown("🔎 Discovery")
    st.markdown("🌐 **Translation**")
    st.markdown("⚙️ Execution")
    st.markdown("📊 Reports")

    st.markdown("---")

    st.markdown("### TRANSLATION MODULE")

    st.markdown(
        f"""
        <div class="gp-card">
            <div class="gp-card-title">SUPPORTED LANGUAGES</div>
            <h2>{len(LANGUAGES)}</h2>
            <div class="gp-muted">
                English + 22 scheduled Indian languages
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("---")

    st.markdown(
        '<div class="gp-muted">GridPulse India | Translation Engine</div>',
        unsafe_allow_html=True
    )


# ============================================================
# 6. HEADER
# ============================================================

st.markdown("""
<div class="gp-header">
    <div class="gp-status">● MULTILINGUAL ANALYTICS</div>
    <h2 style="margin-top:15px;">Translation & Language Intelligence</h2>
    <p>
        Ask electricity-related questions in Indian languages
        and receive data-driven answers in your preferred language.
    </p>
</div>
""", unsafe_allow_html=True)


# ============================================================
# 7. INFORMATION CARDS
# ============================================================

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    <div class="gp-card">
        <div class="gp-card-title">LANGUAGE SUPPORT</div>
        <h2>23</h2>
        <div class="gp-muted">English + 22 Indian languages</div>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div class="gp-card">
        <div class="gp-card-title">INTELLIGENCE ENGINE</div>
        <h2>SVM + KNN</h2>
        <div class="gp-muted">Intent classification and dataset discovery</div>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div class="gp-card">
        <div class="gp-card-title">EXECUTION ENGINE</div>
        <h2>MCP</h2>
        <div class="gp-muted">Structured electricity data retrieval</div>
    </div>
    """, unsafe_allow_html=True)


# ============================================================
# 8. LANGUAGE AND QUESTION INPUT
# ============================================================

st.markdown("## Ask GridPulse")

left, right = st.columns([1, 1])

with left:

    selected_language = st.selectbox(
        "Select your preferred language",
        options=list(LANGUAGES.keys()),
        index=list(LANGUAGES.keys()).index("English")
    )

    st.caption(
        f"Selected language code: {LANGUAGES[selected_language]}"
    )

with right:

    st.markdown("#### Supported query categories")

    st.markdown(
        """
        - Energy shortage
        - Peak electricity demand
        - Fuel-wise generation
        - Power station generation
        - Unit status and outages
        """
    )

question = st.text_area(
    "Enter your electricity question",
    placeholder="Example: Which states experienced the highest electricity shortage?",
    height=130,
    max_chars=2000
)

st.caption(
    "Maximum 2,000 characters. Ask questions related to supported electricity datasets."
)


# ============================================================
# 9. EXECUTE TRANSLATION PIPELINE
# ============================================================

run_col, clear_col = st.columns([3, 1])

with run_col:

    run_query = st.button(
        "⚡ ANALYZE WITH GRIDPULSE",
        use_container_width=True
    )

with clear_col:

    clear_query = st.button(
        "CLEAR",
        use_container_width=True
    )

if clear_query:

    st.session_state.translation_result = None
    st.session_state.last_question = ""

    st.rerun()


if run_query:

    if not question.strip():

        st.warning("Please enter a question first.")

    else:

        st.session_state.translation_result = None

        try:

            with st.spinner(
                "Processing your question through GridPulse Intelligence..."
            ):

                if st.session_state.translation_service is None:

                    st.session_state.translation_service = (
                        GridPulseTranslationService()
                    )

                result = asyncio.run(
                    st.session_state.translation_service.ask(
                        question=question,
                        user_language=selected_language
                    )
                )

                st.session_state.translation_result = result
                st.session_state.last_question = question
                st.session_state.last_language = selected_language

        except Exception as error:

            st.error(
                f"GridPulse could not complete the request: {error}"
            )


# ============================================================
# 10. DISPLAY TRANSLATION RESULTS
# ============================================================

result = st.session_state.translation_result

if result:

    st.markdown("---")

    st.markdown("## Analysis Results")

    status_col, language_col = st.columns(2)

    with status_col:

        if result.get("success"):

            st.success("Agent execution completed.")

        else:

            st.warning(
                result.get(
                    "message",
                    "Agent execution was not successful."
                )
            )

    with language_col:

        if result.get("translation_success"):

            st.success(
                f"Translation status: {result.get('language')}"
            )

        else:

            st.warning(
                "Answer translation was unsuccessful. "
                "The English answer is displayed as fallback."
            )

    # --------------------------------------------------------
    # TRANSLATED ANSWER
    # --------------------------------------------------------

    st.markdown("### 🌐 Answer in Your Selected Language")

    st.markdown(
        f"""
        <div class="gp-result">
            {__import__('html').escape(str(result.get('answer', 'No answer returned.')))}
        </div>
        """,
        unsafe_allow_html=True
    )

    st.download_button(
        label="⬇ Download Answer",
        data=str(result.get("answer", "")),
        file_name="gridpulse_translation.txt",
        mime="text/plain"
    )

    # --------------------------------------------------------
    # ORIGINAL ENGLISH ANSWER
    # --------------------------------------------------------

    with st.expander("View Original English Answer"):

        st.text(result.get("english_answer", ""))

    # --------------------------------------------------------
    # QUESTION TRANSLATION
    # --------------------------------------------------------

    with st.expander("View Question Translation"):

        st.markdown("**Original question**")

        st.write(
            result.get("original_question", "")
        )

        st.markdown("**English question processed by the Agent**")

        st.write(
            result.get("english_question", "")
        )

    # --------------------------------------------------------
    # AGENT EXECUTION DETAILS
    # --------------------------------------------------------

    agent = result.get("agent_response")

    if isinstance(agent, dict):

        st.markdown("---")

        st.markdown("## Intelligence Pipeline")

        intent_col, scope_col, tool_col = st.columns(3)

        with intent_col:

            st.markdown(
                f"""
                <div class="gp-card">
                    <div class="gp-card-title">PREDICTED INTENTS</div>
                    <h3>{len(agent.get('intents', []))}</h3>
                </div>
                """,
                unsafe_allow_html=True
            )

        with scope_col:

            st.markdown(
                f"""
                <div class="gp-card">
                    <div class="gp-card-title">TIME SCOPE</div>
                    <h3>{__import__('html').escape(str(agent.get('time_scope', 'unspecified')).upper())}</h3>
                </div>
                """,
                unsafe_allow_html=True
            )

        with tool_col:

            st.markdown(
                f"""
                <div class="gp-card">
                    <div class="gp-card-title">MCP TOOLS SELECTED</div>
                    <h3>{len(agent.get('selected_tools', []))}</h3>
                </div>
                """,
                unsafe_allow_html=True
            )

        with st.expander("View Intent Classification"):

            st.write(agent.get("intents", []))

        with st.expander("View KNN Dataset Discovery"):

            st.json(
                agent.get("discovered_datasets", [])
            )

        with st.expander("View Selected MCP Tools"):

            st.write(
                agent.get("selected_tools", [])
            )

        with st.expander("View MCP Execution Results"):

            st.json(
                agent.get("results", [])
            )

    # --------------------------------------------------------
    # SERVICE MESSAGE
    # --------------------------------------------------------

    if result.get("message"):

        st.caption(
            "GridPulse status: " + str(result["message"])
        )


# ============================================================
# 11. FOOTER
# ============================================================

st.markdown("---")

st.markdown(
    """
    <div style="text-align:center; color:#7793AE; padding:15px;">
        <b style="color:#14C8FF;">GRIDPULSE INDIA</b><br>
        Multilingual Electricity Intelligence Platform<br>
        <small>Report-based public electricity data | Translation Module</small>
    </div>
    """,
    unsafe_allow_html=True
)
