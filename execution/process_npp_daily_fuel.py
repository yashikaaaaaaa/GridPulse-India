
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


# ============================================================
# 1. PROJECT PATHS AND CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
CATALOGUE_DIR = BASE_DIR / "data" / "catalogue"

SOURCE_PUBLISHER = "Central Electricity Authority / National Power Portal"
SOURCE_PAGE = "https://npp.gov.in/publishedReports"
SHEET_NAME = "CategoryWiseFuelWiseGeneration."

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
CATALOGUE_DIR.mkdir(parents=True, exist_ok=True)

ALL_OUTPUT = PROCESSED_DIR / "npp_daily_fuel_generation.csv"
CATEGORIES_OUTPUT = PROCESSED_DIR / "npp_daily_fuel_categories.csv"
SUMMARIES_OUTPUT = PROCESSED_DIR / "npp_daily_fuel_summaries.csv"
QUALITY_OUTPUT = CATALOGUE_DIR / "npp_daily_fuel_quality.json"


# ============================================================
# 2. AUTOMATIC SOURCE WORKBOOK DISCOVERY
# ============================================================

def discover_latest_workbook():
    """
    Find the newest valid DGR17 daily fuel generation workbook.

    Expected filename:
    npp_daily_fuel_generation_dgr17_DD-MM-YYYY.xls
    """

    pattern = re.compile(
        r"^npp_daily_fuel_generation_dgr17_(\d{2}-\d{2}-\d{4})\.xlsx?$",
        re.IGNORECASE,
    )

    candidates = []

    for file_path in RAW_DIR.iterdir():

        if not file_path.is_file():
            continue

        match = pattern.match(file_path.name)

        if not match:
            continue

        try:
            report_date = datetime.strptime(
                match.group(1),
                "%d-%m-%Y",
            ).date()

            candidates.append((report_date, file_path))

        except ValueError:
            continue

    candidates.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    if not candidates:
        raise FileNotFoundError(
            "No correctly named NPP DGR17 workbook found in "
            f"{RAW_DIR}"
        )

    rejected = []

    for report_date, file_path in candidates:

        try:
            excel_file = pd.ExcelFile(file_path)

            if SHEET_NAME not in excel_file.sheet_names:
                rejected.append(
                    f"{file_path.name}: missing sheet {SHEET_NAME}"
                )
                continue

            data = pd.read_excel(
                excel_file,
                sheet_name=SHEET_NAME,
                header=None,
            )

            if data.empty or len(data.columns) < 11:
                rejected.append(
                    f"{file_path.name}: insufficient workbook structure"
                )
                continue

            if len(data) < 2:
                rejected.append(
                    f"{file_path.name}: insufficient rows"
                )
                continue

            print("Selected source workbook:", file_path.name)
            print("Reporting date:", report_date.isoformat())

            return file_path, report_date.isoformat(), data

        except Exception as error:

            rejected.append(
                f"{file_path.name}: {str(error)}"
            )

    raise ValueError(
        "No valid NPP DGR17 workbook could be loaded:\n"
        + "\n".join(rejected)
    )


# ============================================================
# 3. HELPER FUNCTIONS
# ============================================================

def clean_text(value):
    """Convert Excel cell values into clean uppercase text."""

    if pd.isna(value):
        return ""

    return str(value).strip().upper()


def number(value):
    """Safely convert an Excel cell into a number."""

    if pd.isna(value):
        return None

    try:
        cleaned = str(value).replace(",", "").strip()

        if cleaned in {"", "-", "NA", "N/A"}:
            return None

        return float(cleaned)

    except (ValueError, TypeError):
        return None


def has_measurements(row):
    """Check whether measurement columns contain numeric values."""

    measurements = [
        number(value)
        for value in row.iloc[4:11]
    ]

    return any(value is not None for value in measurements)


def save_safely(data, destination):
    """Save through a temporary file before replacing the old output."""

    temporary_path = destination.with_name(
        destination.stem + ".tmp" + destination.suffix
    )

    data.to_csv(
        temporary_path,
        index=False,
    )

    if (
        not temporary_path.exists()
        or temporary_path.stat().st_size == 0
    ):
        raise ValueError(
            f"Temporary CSV validation failed: {destination.name}"
        )

    os.replace(
        temporary_path,
        destination,
    )


# ============================================================
# 4. DISCOVER AND LOAD ORIGINAL NPP WORKBOOK
# ============================================================

print("=" * 70)
print("GRIDPULSE INDIA - NPP DAILY FUEL PROCESSOR")
print("=" * 70)

INPUT_FILE, REPORT_DATE, df = discover_latest_workbook()

print("\nWorkbook loaded successfully.")
print("Original dimensions:", df.shape)
print("Source sheet:", SHEET_NAME)


# ============================================================
# 5. DEFINE MEASUREMENT COLUMNS
# ============================================================

measurement_columns = {
    4: "monitored_capacity_mw",
    5: "today_program_mu",
    6: "today_actual_mu",
    7: "current_month_program_mu",
    8: "current_month_actual_mu",
    9: "fy_program_mu",
    10: "fy_actual_mu",
}


# ============================================================
# 6. PROCESS FUEL GENERATION DATA
# ============================================================

records = []

current_group = None

for excel_index, row in df.iterrows():

    category = clean_text(row.iloc[1])

    if not category:
        continue

    # Skip numeric/header labels such as "1".
    if not any(character.isalpha() for character in category):
        continue

    row_has_measurements = has_measurements(row)

    # --------------------------------------------------------
    # IDENTIFY SECTION HEADINGS
    # --------------------------------------------------------

    if category in {"THERMAL", "NUCLEAR", "HYDRO"}:

        if not row_has_measurements:
            current_group = category
            continue

    if not row_has_measurements:
        continue

    # --------------------------------------------------------
    # EXTRACT NUMERIC VALUES
    # --------------------------------------------------------

    numeric_values = {
        column_name: number(row.iloc[column_index])
        for column_index, column_name
        in measurement_columns.items()
    }

    # --------------------------------------------------------
    # CLASSIFY RECORD TYPE
    # --------------------------------------------------------

    if category == "TOTAL THERMAL":

        record_type = "category_subtotal"
        fuel_group = "THERMAL"

    elif category == "TOTAL":

        record_type = "national_total"
        fuel_group = "ALL"

    elif category == "BHUTAN IMP.":

        record_type = "import_category"
        fuel_group = "IMPORTS"

    else:

        record_type = "fuel_category"
        fuel_group = current_group

    # --------------------------------------------------------
    # CREATE RECORD
    # --------------------------------------------------------

    record = {
        "reporting_date": REPORT_DATE,
        "fuel_group": fuel_group,
        "fuel_category": category,
        "record_type": record_type,
        **numeric_values,
        "source_file": INPUT_FILE.name,
        "source_sheet": SHEET_NAME,
        "excel_row_number": int(excel_index) + 1,
        "source_publisher": SOURCE_PUBLISHER,
        "source_page": SOURCE_PAGE,
    }

    records.append(record)


# ============================================================
# 7. CREATE PROCESSED DATAFRAME
# ============================================================

result = pd.DataFrame(records)

if result.empty:
    raise ValueError(
        "No fuel-generation records were extracted. "
        "Existing outputs have not been replaced."
    )

print("\nExtracted records:", len(result))

print("\nRecord types:")
print(result["record_type"].value_counts().to_string())


# ============================================================
# 8. VALIDATE REQUIRED FUEL CATEGORIES
# ============================================================

required_categories = {
    "COAL",
    "LIGNITE",
    "NATURAL GAS",
    "DIESEL",
    "HIGH SPEED DIESEL",
    "NAPTHA",
    "NUCLEAR",
    "HYDRO",
}

extracted_categories = set(
    result.loc[
        result["record_type"] == "fuel_category",
        "fuel_category",
    ]
)

missing_categories = required_categories - extracted_categories

if missing_categories:
    raise ValueError(
        f"Missing fuel categories: {sorted(missing_categories)}. "
        "Existing outputs have not been replaced."
    )

fuel_category_count = int(
    (result["record_type"] == "fuel_category").sum()
)

if fuel_category_count != len(required_categories):
    raise ValueError(
        f"Expected {len(required_categories)} fuel categories, "
        f"found {fuel_category_count}. "
        "Existing outputs have not been replaced."
    )

national_total_count = int(
    (result["record_type"] == "national_total").sum()
)

if national_total_count != 1:
    raise ValueError(
        f"Expected one national total, found {national_total_count}."
    )

thermal_subtotal_count = int(
    (result["record_type"] == "category_subtotal").sum()
)

if thermal_subtotal_count != 1:
    raise ValueError(
        f"Expected one thermal subtotal, found {thermal_subtotal_count}."
    )

import_count = int(
    (result["record_type"] == "import_category").sum()
)

if import_count != 1:
    raise ValueError(
        f"Expected one import category, found {import_count}."
    )

if not result["reporting_date"].eq(REPORT_DATE).all():
    raise ValueError(
        "Inconsistent reporting dates found in extracted records."
    )

print("\nFuel category and record structure checks: PASSED")


# ============================================================
# 9. CHECK DUPLICATE CANDIDATES
# ============================================================

duplicate_columns = [
    "reporting_date",
    "fuel_group",
    "fuel_category",
    "record_type",
]

duplicate_mask = result.duplicated(
    subset=duplicate_columns,
    keep=False,
)

duplicate_candidates = result[duplicate_mask].copy()

print(
    "\nDuplicate candidates:",
    len(duplicate_candidates),
)

# Records are not automatically deleted.
# Duplicate candidates are preserved for investigation.


# ============================================================
# 10. VALIDATE IMPORTANT GENERATION VALUES
# ============================================================

national_total = result[
    result["record_type"] == "national_total"
].iloc[0]

nuclear = result[
    result["fuel_category"] == "NUCLEAR"
].iloc[0]

hydro = result[
    result["fuel_category"] == "HYDRO"
].iloc[0]

thermal = result[
    result["record_type"] == "category_subtotal"
].iloc[0]


# Validate that important actual-generation values exist.
# Do not compare them with hardcoded values from an older report.

important_values = {
    "nuclear_today_actual_mu": nuclear["today_actual_mu"],
    "hydro_today_actual_mu": hydro["today_actual_mu"],
    "thermal_today_actual_mu": thermal["today_actual_mu"],
    "national_today_actual_mu": national_total["today_actual_mu"],
    "national_month_actual_mu": national_total["current_month_actual_mu"],
    "national_fy_actual_mu": national_total["fy_actual_mu"],
}

missing_important_values = [
    name
    for name, value in important_values.items()
    if value is None
]

if missing_important_values:
    raise ValueError(
        "Missing important generation measurements: "
        f"{missing_important_values}. "
        "Existing outputs have not been replaced."
    )

print("\nImportant generation measurement checks: PASSED")


# ============================================================
# 11. DISPLAY EXTRACTED RECORDS
# ============================================================

display_columns = [
    "fuel_group",
    "fuel_category",
    "record_type",
    "today_actual_mu",
    "current_month_actual_mu",
    "fy_actual_mu",
]

print("\nExtracted records:")
print(
    result[display_columns].to_string(index=False)
)


# ============================================================
# 12. PREPARE SEPARATE DATASETS
# ============================================================

categories = result[
    result["record_type"].isin([
        "fuel_category",
        "import_category",
    ])
].copy()

summaries = result[
    result["record_type"].isin([
        "category_subtotal",
        "national_total",
    ])
].copy()

if categories.empty or summaries.empty:
    raise ValueError(
        "Category or summary dataset is empty. "
        "Existing outputs have not been replaced."
    )


# ============================================================
# 13. CREATE DATA QUALITY REPORT
# ============================================================

quality_report = {
    "dataset_id": "npp_daily_fuel_generation",
    "dataset_name": "NPP Daily Fuel-wise Generation",
    "publisher": SOURCE_PUBLISHER,
    "source_page": SOURCE_PAGE,
    "source_file": INPUT_FILE.name,
    "source_sheet": SHEET_NAME,
    "reporting_date": REPORT_DATE,
    "processed_at_utc": datetime.now(timezone.utc).isoformat(),
    "original_rows": int(len(df)),
    "original_columns": int(len(df.columns)),
    "processed_records": int(len(result)),
    "fuel_category_count": fuel_category_count,
    "import_category_count": import_count,
    "subtotal_count": thermal_subtotal_count,
    "national_total_count": national_total_count,
    "duplicate_candidate_count": int(len(duplicate_candidates)),
    "missing_required_categories": sorted(missing_categories),
    "important_measurement_checks": "passed",
    "validation": {
        "status": "passed",
        "reporting_date_consistent": True,
        "required_categories_present": True,
        "national_total_present": True,
        "thermal_subtotal_present": True,
        "import_record_present": True,
        "important_measurements_present": True,
    },
    "measurement_units": {
        "capacity": "MW",
        "generation": "MU",
    },
    "record_type_counts": {
        str(key): int(value)
        for key, value in result["record_type"].value_counts().items()
    },
    "notes": [
        "Source workbook selected automatically from available DGR17 reports.",
        "Reporting date is extracted from the source filename.",
        "MU means million units of electricity.",
        "Thermal subtotal must not be added to its fuel categories.",
        "National total must not be added to individual categories.",
        "Bhutan imports are shown separately.",
        "Only rows with valid category labels and measurements are processed.",
        "Duplicate candidates are reported but not automatically deleted.",
        "Generation values are validated for presence, not against an older report.",
        "Original workbook is preserved.",
    ],
    "output_files": [
        str(ALL_OUTPUT.relative_to(BASE_DIR)),
        str(CATEGORIES_OUTPUT.relative_to(BASE_DIR)),
        str(SUMMARIES_OUTPUT.relative_to(BASE_DIR)),
    ],
}


# ============================================================
# 14. SAVE PROCESSED DATASETS SAFELY
# ============================================================

save_safely(result, ALL_OUTPUT)
save_safely(categories, CATEGORIES_OUTPUT)
save_safely(summaries, SUMMARIES_OUTPUT)

quality_temp_path = QUALITY_OUTPUT.with_name(
    QUALITY_OUTPUT.stem + ".tmp" + QUALITY_OUTPUT.suffix
)

with open(
    quality_temp_path,
    "w",
    encoding="utf-8",
) as file:

    json.dump(
        quality_report,
        file,
        indent=4,
        ensure_ascii=False,
    )

os.replace(
    quality_temp_path,
    QUALITY_OUTPUT,
)


# ============================================================
# 15. FINAL OUTPUT
# ============================================================

print("\nOUTPUT FILES")
print("-" * 70)

print(ALL_OUTPUT)
print(CATEGORIES_OUTPUT)
print(SUMMARIES_OUTPUT)
print(QUALITY_OUTPUT)

print("\nGRIDPULSE DAILY FUEL PROCESSING FINISHED")
print("=" * 70)
