
from pathlib import Path
import sys

import duckdb
import pandas as pd
import streamlit as st

# ============================================================
# 1. PROJECT PATHS AND IMPORTS
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from discovery.knn_discovery import (
    GridPulseDiscovery,
    DATASET_METADATA,
    DATABASE_FILE,
    verify_database,
)

# ============================================================
# 2. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="GridPulse | Discovery",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# 3. GRIDPULSE THEME
# ============================================================

st.markdown(
    """
    <style>
    .stApp {
        background: #030F22;
        color: #F2F8FF;
    }

    [data-testid="stSidebar"] {
        background: #071A34;
        border-right: 1px solid #163653;
    }

    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    h1, h2, h3 {
        color: #F2F8FF !important;
    }

    p, label, .stMarkdown {
        color: #D5E2F0;
    }

    div[data-testid="stMetric"] {
        background: #0B2140;
        border: 1px solid #163B5B;
        padding: 18px;
        border-radius: 12px;
    }

    div[data-testid="stMetricValue"] {
        color: #14C8FF;
    }

    .stButton > button {
        background: #14C8FF;
        color: #03172A;
        font-weight: 700;
        border: none;
        border-radius: 8px;
        min-height: 44px;
    }

    .stButton > button:hover {
        background: #65DEFF;
        color: #03172A;
    }

    div[data-testid="stTextArea"] textarea {
        background: #0B2140;
        color: white;
        border: 1px solid #245070;
        border-radius: 9px;
    }

    .gp-card {
        background: #0B2140;
        border: 1px solid #163B5B;
        border-radius: 12px;
        padding: 18px;
        margin-bottom: 12px;
    }

    .gp-muted {
        color: #9EB2C8;
        font-size: 13px;
    }

    .gp-score {
        color: #14C8FF;
        font-size: 23px;
        font-weight: 700;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================
# 4. MODEL INITIALIZATION
# ============================================================

@st.cache_resource
def load_discovery_model():
    return GridPulseDiscovery()


try:
    discovery = load_discovery_model()
except Exception as exc:
    st.error(f"Discovery model initialization failed: {exc}")
    st.stop()

# ============================================================
# 5. SIDEBAR
# ============================================================

with st.sidebar:

    st.markdown("# ⚡ GRIDPULSE")

    st.caption("INDIA · ELECTRICITY INTELLIGENCE")

    st.divider()

    st.markdown("### DISCOVERY MODULE")

    st.info(
        "Find relevant electricity datasets using "
        "natural-language questions."
    )

    st.markdown("### MODEL")

    st.write("**KNN + TF-IDF**")

    st.caption("Cosine similarity · Unigrams and bigrams")

    st.divider()

    st.markdown("### CATALOGUE")

    st.metric(
        "Registered datasets",
        len(DATASET_METADATA),
    )

    st.markdown("### DATA SOURCE")

    st.write("CEA · National Power Portal")

    st.caption("Report-based public electricity data")

    st.divider()

    st.caption("GridPulse India · ML Project")

# ============================================================
# 6. HEADER
# ============================================================

st.markdown(
    """
    <p style="
        color:#14C8FF;
        font-weight:700;
        letter-spacing:2px;
    ">
        GRIDPULSE INDIA / DISCOVERY
    </p>
    """,
    unsafe_allow_html=True,
)

st.title("Discover Electricity Datasets")

st.markdown(
    "Search India's public electricity data catalogue using "
    "natural-language questions. The KNN model ranks datasets "
    "according to textual similarity."
)

st.divider()

# ============================================================
# 7. DATABASE STATUS
# ============================================================

db_exists = DATABASE_FILE.exists()

if db_exists:

    try:

        with duckdb.connect(
            str(DATABASE_FILE),
            read_only=True,
        ) as con:

            tables = {
                row[0]
                for row in con.execute("SHOW TABLES").fetchall()
            }

        db_status = "Connected"
        db_color = "🟢"

    except Exception as exc:

        tables = set()
        db_status = "Connection error"
        db_color = "🔴"

        st.error(f"Database connection failed: {exc}")

else:

    tables = set()
    db_status = "Not found"
    db_color = "🔴"

# ============================================================
# 8. DASHBOARD METRICS
# ============================================================

m1, m2, m3, m4 = st.columns(4)

m1.metric(
    "Datasets",
    len(DATASET_METADATA),
)

m2.metric(
    "KNN algorithm",
    "Active",
)

m3.metric(
    "Database tables",
    len(tables),
)

m4.metric(
    "Database",
    db_status,
)

st.caption(
    f"{db_color} Database: {DATABASE_FILE}"
)

# ============================================================
# 9. DISCOVERY SEARCH
# ============================================================

st.markdown("## Ask the Discovery Engine")

examples = [
    "Which states have the highest electricity shortages?",
    "Compare peak power demand across states.",
    "Which power stations generated the most electricity today?",
    "Which power station units are under outage?",
    "Compare today's electricity generation across fuel categories.",
    "Show monthly electricity generation by fuel type.",
]

selected_example = st.selectbox(
    "Try an example question",
    ["Choose an example..."] + examples,
)

default_question = (
    selected_example
    if selected_example != "Choose an example..."
    else ""
)

question = st.text_area(
    "Enter your electricity question",
    value=default_question,
    height=100,
    placeholder="Example: Which states have the highest energy deficit?",
)

top_k = st.slider(
    "Number of datasets to retrieve",
    min_value=1,
    max_value=len(DATASET_METADATA),
    value=3,
)

search_clicked = st.button(
    "⚡ Discover Relevant Datasets",
    use_container_width=True,
)

# ============================================================
# 10. PROCESS DISCOVERY REQUEST
# ============================================================

if search_clicked:

    if not question.strip():

        st.warning("Please enter an electricity question.")

    else:

        try:

            with st.spinner(
                "Analysing your question using KNN..."
            ):

                response = discovery.discover(
                    question=question,
                    top_k=top_k,
                )

                results = verify_database(
                    response["results"]
                )

            st.session_state["discovery_question"] = question

            st.session_state["discovery_results"] = results

            st.session_state["discovery_message"] = (
                response["message"]
            )

        except Exception as exc:

            st.error(f"Discovery failed: {exc}")

# ============================================================
# 11. DISPLAY DISCOVERY RESULTS
# ============================================================

if "discovery_results" in st.session_state:

    results = st.session_state["discovery_results"]

    st.divider()

    st.markdown("## Discovery Results")

    st.markdown(
        f"**Question:** {st.session_state['discovery_question']}"
    )

    st.info(
        st.session_state["discovery_message"]
    )

    if not results:

        st.warning(
            "No sufficiently relevant dataset was found. "
            "Try using different electricity-related terms."
        )

    else:

        for index, item in enumerate(results, start=1):

            score = item["similarity_score"]

            available = (
                item["database_status"] == "Available"
            )

            with st.container(border=True):

                left, right = st.columns([4, 1])

                with left:

                    st.markdown(
                        f"### {index}. {item['dataset_id']}"
                    )

                    st.caption(
                        f"Database table: {item['table']}"
                    )

                with right:

                    st.markdown(
                        f"""
                        <div class="gp-score">
                            {score:.4f}
                        </div>
                        <div class="gp-muted">
                            Similarity score
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                st.progress(
                    min(max(score, 0.0), 1.0)
                )

                a, b = st.columns(2)

                with a:

                    if available:

                        st.success(
                            f"Database available · "
                            f"{item['available_records']:,} records"
                        )

                    else:

                        st.error(
                            item["database_status"]
                        )

                with b:

                    st.caption(
                        f"{len(item['available_fields'])} available fields"
                    )

                with st.expander(
                    "View dataset description and fields"
                ):

                    st.write(item["description"])

                    st.markdown("**Available fields**")

                    st.write(
                        ", ".join(item["available_fields"])
                    )

                if available:

                    with st.expander(
                        "Preview database records"
                    ):

                        try:

                            with duckdb.connect(
                                str(DATABASE_FILE),
                                read_only=True,
                            ) as con:

                                preview = con.execute(
                                    f'SELECT * FROM "{item["table"]}" LIMIT 10'
                                ).fetchdf()

                            if preview.empty:

                                st.info(
                                    "The table contains no records."
                                )

                            else:

                                st.dataframe(
                                    preview,
                                    use_container_width=True,
                                    hide_index=True,
                                )

                        except Exception as exc:

                            st.error(
                                f"Preview unavailable: {exc}"
                            )

# ============================================================
# 12. REGISTERED DATASET CATALOGUE
# ============================================================

st.divider()

st.markdown("## Registered Dataset Catalogue")

catalogue_rows = []

for dataset in DATASET_METADATA:

    catalogue_rows.append({

        "Dataset ID": dataset["dataset_id"],

        "Database table": dataset["table"],

        "Fields": len(dataset["fields"]),

        "Description": (
            dataset["description"][:115] + "..."
        ),

    })

st.dataframe(
    pd.DataFrame(catalogue_rows),
    use_container_width=True,
    hide_index=True,
)

# ============================================================
# 13. FOOTER
# ============================================================

st.divider()

st.caption(
    "GridPulse India | Discovery Module | "
    "TF-IDF + K-Nearest Neighbors | DuckDB"
)

st.caption(
    "Similarity scores indicate textual relevance, "
    "not probability or dataset quality. "
    "Source data are published electricity reports, "
    "not live grid telemetry."
)
