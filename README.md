# ⚡ GridPulse India

### ML-Based Electricity Data Discovery, Multilingual Interpretation and Execution Platform

<p align="center">
  **Smart Insights. Stable Power. A Brighter India.**
</p>

<p align="center">
  <a href="https://gridpulse-india.onrender.com/">Live Application</a> •
  <a href="https://github.com/yashikaaaaaaa/GridPulse-India">GitHub Repository</a>
</p>

---

## 1. Project Overview

GridPulse India is a machine learning-based electricity data intelligence platform designed to make publicly available Indian electricity datasets easier to discover, understand and analyse.

Electricity-related information is published across multiple government portals and datasets, often in different formats, structures and reporting periods. Finding the right dataset, interpreting user questions and extracting meaningful information can require considerable manual effort.

GridPulse India addresses this challenge through an integrated platform organised into three major implementation levels:

1. **Discovery** – Identifies relevant electricity datasets using machine learning-based retrieval.
2. **Translation** – Interprets user queries and supports multilingual interaction.
3. **Execution** – Processes user requests, queries structured electricity data and presents analytical results.

The three levels work together through a shared application architecture and Model Context Protocol (MCP) integration. They are implementation levels within one integrated application, not separate dashboards.

## 2. Problem Statement

Public electricity datasets are distributed across multiple sources and are not always easy for users to locate, interpret or analyse.

Users may face difficulties in:

- Finding datasets relevant to a specific electricity-related question.
- Understanding datasets with different structures and reporting periods.
- Interpreting technical electricity terminology.
- Accessing electricity information through natural-language queries.
- Extracting meaningful analytical insights from structured data.

There is a need for an integrated platform that simplifies these processes through machine learning, data processing and structured tool integration.

## 3. Objectives

- Develop a unified platform for Indian electricity data.
- Implement machine learning-based dataset discovery.
- Develop an intelligent query interpretation mechanism.
- Support multilingual interaction.
- Enable structured querying and processing of electricity datasets.
- Integrate the three levels using MCP tools and resources.
- Present analytical outputs through interactive dashboards.
- Improve accessibility and usability of public electricity information.

## 4. Three-Level Project Architecture

GridPulse India is divided into three major implementation levels. Each level has its own functionality and can be explained independently during project evaluation.

### Level 1 – Discovery

**Purpose:** Find the most relevant electricity dataset based on a user's query.

Key implementation areas:

- Collection of public electricity datasets.
- Dataset preprocessing and standardisation.
- Metadata extraction and catalogue creation.
- K-Nearest Neighbours (KNN)-based dataset discovery.
- TF-IDF-based text representation and similarity retrieval.
- Dataset relevance evaluation.

**Expected output:** Relevant datasets and their associated metadata based on the user's query.

### Level 2 – Translation

**Purpose:** Interpret user queries and make electricity information more accessible through multilingual interaction.

Key implementation areas:

- User query interpretation.
- Support for Indian-language interaction.
- Intent classification using machine learning.
- Support for electricity-related query categories.
- Integration with the Discovery and Execution levels.

**ML implementation:** Support Vector Machine (SVM)-based intent classification and saved intent-classification models.

**Expected output:** Interpreted user queries and structured intent information that can be passed to the next level.

### Level 3 – Execution

**Purpose:** Execute data-related operations and generate meaningful analytical results.

Key implementation areas:

- Query parsing and processing.
- Dataset-specific query execution.
- DuckDB database integration.
- Electricity generation and consumption data analysis.
- MCP-based tool execution.
- Machine learning experiments and evaluation.
- Visualisation of analytical results.

**Expected output:** Structured query results, analytical insights and model outputs where implemented.

## 5. System Architecture

The overall system follows a layered architecture.

```mermaid
flowchart TD
    A[User] --> B[GridPulse India Dashboard]

    B --> C[Level 1: Discovery]
    B --> D[Level 2: Translation]
    B --> E[Level 3: Execution]

    C --> F[KNN Dataset Discovery]
    D --> G[SVM Intent Classification]
    D --> H[Multilingual Query Support]
    E --> I[Query Processing and Analysis]

    F --> J[MCP Integration]
    G --> J
    H --> J
    I --> J

    J --> K[DuckDB Database]
    K --> L[Public Electricity Datasets]

    J --> M[Results and Insights]
    M --> N[Integrated Dashboard]
```

The three levels communicate through the integrated application and MCP layer. DuckDB provides structured access to processed electricity datasets.

## 6. Dataset Sources

The project uses publicly available electricity-related information from Indian sources, including:

- Central Electricity Authority (CEA).
- National Power Portal (NPP).
- Vidyut PRAVAH is a referenced public dashboard, but is not currently an
  integrated GridPulse data source.

The locally ingested CEA and NPP datasets cover electricity supply position,
generation, peak demand, power stations, generating units and fuel-related
information. No Vidyut PRAVAH connector or records are currently available in
the application database. The Agent reports this limitation rather than
substituting CEA or NPP results for Vidyut data.

Data formats may include CSV, Excel and PDF files.

**Note:** GridPulse India works with collected and processed public datasets. It should not be interpreted as a live electricity-grid monitoring system.

## 7. Technologies Used

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Frontend and Dashboard | Streamlit |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn |
| Dataset Retrieval | KNN, TF-IDF |
| Intent Classification | SVM |
| Database | DuckDB |
| MCP Integration | FastMCP |
| Backend | FastAPI |
| Data Visualisation | Plotly |
| HTTP Requests | Requests, HTTPX |
| Version Control | Git, GitHub |
| Deployment | Render |

## 8. Machine Learning Methodology

The project uses machine learning techniques at different stages.

### 8.1 KNN-Based Dataset Discovery

KNN is used to retrieve relevant datasets based on query similarity and dataset representations.

### 8.2 SVM-Based Intent Classification

SVM-based classification is used to identify the category of electricity-related user queries.

### 8.3 Generation Analysis Experiments

Regression experiments can be used to analyse monthly electricity generation using relevant historical and plant-related features, where implemented.

Model evaluation should be reported using actual experimental outputs, including appropriate metrics such as:

- Mean Absolute Error (MAE).
- Root Mean Squared Error (RMSE).
- R-squared (R²).

Actual model scores should be included only after verification from the evaluation reports.

## 9. MCP Integration

GridPulse India uses the Model Context Protocol (MCP) to organise communication between the intelligent query workflow and the data execution functionality.

The integration supports:

- Dataset discovery operations.
- Query interpretation and coordination.
- Dataset-specific execution tools.
- Structured access to electricity data.
- Retrieval of query results and associated information.

The integrated workflow connects intent classification, dataset discovery, time-scope coordination, MCP tool selection and DuckDB-based execution.

## 10. Application Modules

The integrated application includes the following sections:

| Module | Function |
|---|---|
| Dashboard | Overview of electricity data and insights |
| Discovery | Dataset discovery and catalogue access |
| Translation | Query interpretation and multilingual interaction |
| Execution | Structured data querying and analysis |
| GridPulse Agent | Coordinated query workflow |
| Weather Insights | Weather-related contextual information, where available |
| Energy Advisor | Electricity-related insights |
| Project Data Laboratory | Internal, read-only view of project datasets and DuckDB |
| Settings | Application configuration |
| About | Project information |

## 11. Project Structure – Distribution Across Three Levels

The GridPulse India project is organised into three implementation levels, supported by common application, database and integration components.

### Level 1 – Discovery

Responsible for collecting, processing, cataloguing and retrieving relevant electricity datasets.

```text
discovery/
│
├── knn_discovery.py
├── evaluate_knn.py
└── Other discovery and evaluation modules

data/
│
├── raw/
├── processed/
└── catalogue/
```

**Responsibilities:**

- Dataset collection and preprocessing.
- Metadata and catalogue management.
- TF-IDF-based text representation.
- KNN-based dataset retrieval.
- Dataset relevance evaluation.

### Level 2 – Translation

Responsible for interpreting user queries, classifying their intent and supporting multilingual interaction.

```text
translation/
│
├── language_config.py
├── translation_service.py
├── translator.py
└── Other translation modules

agent/
│
├── multi_intent_agent.py
└── Other query interpretation modules
```

**Responsibilities:**

- Query interpretation.
- SVM-based intent classification.
- Language configuration and multilingual support.
- Intent prediction and coordination.
- Passing structured query information to the next level.

### Level 3 – Execution

Responsible for processing interpreted queries, accessing structured datasets and generating analytical results.

```text
execution/
│
├── query_engine.py
└── Other execution modules

mcp/
│
└── server.py
```

**Responsibilities:**

- Query parsing and processing.
- DuckDB-based data access.
- MCP tool execution.
- Structured electricity data analysis.
- Returning results to the integrated application.

### Shared Application and Supporting Components

The following folders support all three levels and are not independent implementation levels.

```text
GridPulse-India/
│
├── frontend/
│   ├── main_app.py
│   └── assets/
│
├── backend/
│   └── main.py
│
├── tests/
│
├── reports/
│
├── requirements.txt
├── .gitignore
└── README.md
```

**Shared responsibilities:**

- `frontend/` – Hosts the single integrated Streamlit dashboard.
- `backend/` – Provides backend application functionality.
- `tests/` – Contains testing and validation scripts.
- `reports/` – Stores project reports and related documentation.
- `requirements.txt` – Lists Python dependencies.

**Important:** The three levels are logically separated by their responsibilities. They work together inside one GridPulse India application through shared components and MCP integration. The folder layout above is a logical presentation of the architecture; it does not require creating duplicate folders or moving existing files.

## 12. Installation and Execution

### Prerequisites

- Python 3.12 recommended for the deployment environment.
- Git.
- Visual Studio Code or another Python IDE.

### Step 1: Clone the repository

```bash
git clone https://github.com/yashikaaaaaaa/GridPulse-India.git
```

### Step 2: Open the project directory

```bash
cd GridPulse-India
```

### Step 3: Create a virtual environment

```bash
python -m venv .venv
```

### Step 4: Activate the environment

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

### Step 5: Install dependencies

```bash
pip install -r requirements.txt
```

### Step 6: Run the application

```bash
streamlit run frontend/main_app.py
```

The application will be available at the local URL displayed in the terminal, usually:

```text
http://localhost:8501
```

### Environment configuration

Copy `.env.example` to `.env` for local development and keep secrets out of
version control. `AUTH_SECRET_KEY` and the `GRIDPULSE_SMTP_*` settings are
needed for secure account sessions and real email verification.
`DATA_GOV_API_KEY` is only needed by connectors that use data.gov.in.
On Render, configure these values as environment secrets and use a persistent
disk path for `GRIDPULSE_ACCOUNT_DB`.

### Local electricity-bill OCR

Scanned electricity bills are processed locally with Tesseract OCR. Install
the Tesseract application on the machine running Streamlit and add it to `PATH`,
or set `TESSERACT_CMD` in `.env` to the full executable path. PDF page
rasterization uses `pypdfium2`. GridPulse does not upload bills to an OCR
service; bill fields remain in the current Streamlit session and require user
review before a summary is shown.

### Internal Project Data Laboratory

The developer/faculty data viewer is disabled by default. To enable it for a trusted local demonstration, set `GRIDPULSE_ENABLE_DATA_LAB=true` in the process environment before starting Streamlit. It inspects the existing `data/processed/gridpulse.duckdb`, raw inputs, processed outputs, and catalogue metadata without modifying them. Keep it disabled on public deployments unless access to the application is restricted.

## 13. Deployment

GridPulse India is deployed using Render.

**Live Application:**  
https://gridpulse-india.onrender.com/

**Source Repository:**  
https://github.com/yashikaaaaaaa/GridPulse-India

## 14. Team Members

| Sl. No. | Student Name | USN |
|---|---|---|
| 1 | Chiranjeevi Chiranth L | 1DT24CD010 |
| 2 | Samarth A N | 1DT25CD406 |
| 3 | Yashika Mohanty | 1DT25CD408 |

**Project Guide:** To be updated.

**Department:** Computer Science and Engineering (Data Science)

**Institution:** Dayananda Sagar Academy of Technology and Management

**Review Date:** 21 December 2026

## 15. Future Enhancements

- Expand the coverage of Indian electricity datasets.
- Improve dataset retrieval and query classification.
- Extend Indian-language support.
- Add more electricity-generation analysis experiments.
- Improve analytical visualisations and reporting.
- Expand automated data ingestion and validation.
- Improve system scalability and query performance.

## 16. Conclusion

GridPulse India provides an integrated approach to discovering, interpreting and analysing public electricity datasets.

By dividing the platform into Discovery, Translation and Execution levels, the system organises its functionality into clear and explainable stages.

The integration of machine learning, structured data processing, DuckDB, MCP and interactive visualisation creates a unified platform for accessing and analysing Indian electricity information.

## 17. References

1. Central Electricity Authority (CEA), Government of India – https://cea.nic.in/
2. National Power Portal, Government of India – https://npp.gov.in/
3. Vidyut PRAVAH public dashboard – https://vidyutpravah.in/ (referenced, not integrated)
4. India Climate & Energy Dashboard API root – https://icedapi.niti.gov.in/ (current public API contract not verified)
5. Scikit-learn Documentation – https://scikit-learn.org/
6. Streamlit Documentation – https://docs.streamlit.io/
7. DuckDB Documentation – https://duckdb.org/docs/
8. Model Context Protocol Documentation – https://modelcontextprotocol.io/
9. FastAPI Documentation – https://fastapi.tiangolo.com/
10. Plotly Documentation – https://plotly.com/python/

---

<p align="center">
  **GridPulse India**
  
  Smart Insights. Stable Power. A Brighter India. ⚡
</p>
