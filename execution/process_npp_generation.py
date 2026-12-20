
from pathlib import Path
from datetime import datetime, timezone
import json
import re
import os

import pandas as pd


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
CATALOGUE_DIR = ROOT / "data" / "catalogue"

DATASET_PREFIX = "npp_monthly_actual_detail_"

COLUMN_MAP = {
    "record_name": 0,
    "fuel_category": 2,
    "monitored_capacity_mw": 6,
    "annual_target_generation_gwh": 7,
    "monthly_program_generation_gwh": 8,
    "monthly_actual_generation_gwh": 10,
    "monthly_previous_year_generation_gwh": 11,
    "monthly_program_achievement_pct": 12,
    "monthly_year_on_year_pct": 13,
    "cumulative_program_generation_gwh": 14,
    "cumulative_actual_generation_gwh": 15,
    "cumulative_previous_period_generation_gwh": 16,
    "cumulative_program_achievement_pct": 17,
    "cumulative_year_on_year_pct": 19,
    "monthly_plf_program_pct": 20,
    "monthly_plf_actual_pct": 21,
    "monthly_plf_previous_year_pct": 22,
    "cumulative_plf_program_pct": 24,
    "cumulative_plf_actual_pct": 25,
    "cumulative_plf_previous_period_pct": 26
}

NUMERIC_FIELDS = [
    name for name in COLUMN_MAP
    if name not in {"record_name", "fuel_category"}
]


# ============================================================
# 2. STATE AND REGION REFERENCES
# ============================================================

STATE_ALIASES = {
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "andaman-nicobar": "Andaman and Nicobar Islands",
    "andaman- nicobar": "Andaman and Nicobar Islands",
    "andhra pradesh": "Andhra Pradesh",
    "arunachal pradesh": "Arunachal Pradesh",
    "assam": "Assam",
    "bihar": "Bihar",
    "chandigarh": "Chandigarh",
    "chhattisgarh": "Chhattisgarh",
    "dadra & nagar haveli and daman & diu":
        "Dadra and Nagar Haveli and Daman and Diu",
    "dadra and nagar haveli and daman and diu":
        "Dadra and Nagar Haveli and Daman and Diu",
    "delhi": "Delhi",
    "goa": "Goa",
    "gujarat": "Gujarat",
    "haryana": "Haryana",
    "himachal pradesh": "Himachal Pradesh",
    "jammu and kashmir": "Jammu and Kashmir",
    "jammu & kashmir": "Jammu and Kashmir",
    "ladakh": "Ladakh",
    "jharkhand": "Jharkhand",
    "karnataka": "Karnataka",
    "kerala": "Kerala",
    "keralam": "Kerala",
    "lakshadweep": "Lakshadweep",
    "madhya pradesh": "Madhya Pradesh",
    "maharashtra": "Maharashtra",
    "manipur": "Manipur",
    "meghalaya": "Meghalaya",
    "mizoram": "Mizoram",
    "nagaland": "Nagaland",
    "odisha": "Odisha",
    "orissa": "Odisha",
    "puducherry": "Puducherry",
    "pondicherry": "Puducherry",
    "punjab": "Punjab",
    "rajasthan": "Rajasthan",
    "sikkim": "Sikkim",
    "tamil nadu": "Tamil Nadu",
    "telangana": "Telangana",
    "tripura": "Tripura",
    "uttar pradesh": "Uttar Pradesh",
    "uttarakhand": "Uttarakhand",
    "west bengal": "West Bengal"
}

SECTOR_ALIASES = {
    "CENTRAL SECTOR": "Central Sector",
    "STATE SECTOR": "State Sector",
    "PVT SECTOR": "Private Sector",
    "PRIVATE SECTOR": "Private Sector"
}

REGIONS = [
    "NORTHERN REGION",
    "SOUTHERN REGION",
    "EASTERN REGION",
    "WESTERN REGION",
    "NORTH EASTERN REGION",
    "NORTH-EASTERN REGION"
]


# ============================================================
# 3. TEXT CLEANING
# ============================================================

def clean_text(value):

    if pd.isna(value):
        return ""

    return re.sub(
        r"\s+",
        " ",
        str(value)
    ).strip()


def normalise_text(value):
    return clean_text(value).upper()


def identify_state(value):

    return STATE_ALIASES.get(
        clean_text(value).casefold()
    )


def identify_sector(value):

    return SECTOR_ALIASES.get(
        normalise_text(value)
    )


def identify_region(value):

    text = normalise_text(value)

    for region in REGIONS:

        if region in text:
            return region.title()

    return None


# ============================================================
# 4. REPORTING PERIOD DETECTION
# ============================================================

def parse_period_string(value):

    if not value:
        return None

    value = str(value).strip().upper()

    formats = [
        "%b-%Y",
        "%B-%Y",
        "%b %Y",
        "%B %Y",
        "%Y-%m"
    ]

    for date_format in formats:

        try:
            return datetime.strptime(
                value,
                date_format
            ).strftime("%Y-%m")

        except ValueError:
            continue

    return None


def period_from_filename(path):

    stem = path.stem

    if not stem.startswith(DATASET_PREFIX):
        return None

    period_text = stem[len(DATASET_PREFIX):]

    return parse_period_string(period_text)


def detect_reporting_period(df):

    heading_text = " ".join(
        clean_text(value)
        for value in df.iloc[:10].values.flatten()
        if not pd.isna(value)
    )

    patterns = [
        r"PERIOD\s*:\s*([A-Z]{3,9}[- ]\d{4})",
        r"FOR\s+THE\s+MONTH\s+OF\s+([A-Z]{3,9}[- ]\d{4})",
        r"MONTH\s*:\s*([A-Z]{3,9}[- ]\d{4})"
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            heading_text,
            re.IGNORECASE
        )

        if match:
            return parse_period_string(match.group(1))

    return None


# ============================================================
# 5. DYNAMIC MONTHLY WORKBOOK DISCOVERY
# ============================================================

def discover_monthly_workbooks():

    if not RAW_DIR.exists():

        raise FileNotFoundError(
            f"Raw directory not found: {RAW_DIR}"
        )

    candidates = []

    for path in RAW_DIR.iterdir():

        if not path.is_file():
            continue

        if path.suffix.lower() not in {".xls", ".xlsx"}:
            continue

        period = period_from_filename(path)

        if period:
            candidates.append((period, path))

    candidates.sort(
        key=lambda item: item[0],
        reverse=True
    )

    if not candidates:

        raise FileNotFoundError(
            "No valid NPP monthly actual detail workbook found."
        )

    return candidates


# ============================================================
# 6. NUMERIC EXTRACTION
# ============================================================

def extract_numeric_values(row):

    values = {}

    for field in NUMERIC_FIELDS:

        column_index = COLUMN_MAP[field]

        value = pd.to_numeric(
            row.iloc[column_index],
            errors="coerce"
        )

        values[field] = (
            None if pd.isna(value)
            else float(value)
        )

    return values


def row_has_measurements(values):

    return any(
        value is not None
        for value in values.values()
    )


# ============================================================
# 7. RECORD CLASSIFICATION
# ============================================================

def classify_record(
    label,
    fuel,
    region,
    state_found,
    sector_found
):

    label_upper = normalise_text(label)

    if label_upper.startswith("TOTAL"):
        return "aggregate_total"

    if identify_region(label) and region:
        return "region_summary"

    if state_found:
        return "state_summary"

    if sector_found and fuel:
        return "sector_fuel_summary"

    if sector_found:
        return "sector_summary"

    if fuel:
        return "company_or_fuel_group"

    return "plant_candidate"


# ============================================================
# 8. PROCESS WORKBOOK RECORDS
# ============================================================

def process_workbook(
    df,
    reporting_period,
    input_file
):

    records = []
    ignored_context_rows = []

    current_region = None
    current_state = None
    current_sector = None

    # Excel rows 1-11 contain workbook headers.
    for row_index in range(11, len(df)):

        row = df.iloc[row_index]

        label = clean_text(
            row.iloc[COLUMN_MAP["record_name"]]
        )

        fuel = clean_text(
            row.iloc[COLUMN_MAP["fuel_category"]]
        )

        numeric_values = extract_numeric_values(row)
        has_measurements = row_has_measurements(numeric_values)

        if not label:

            ignored_context_rows.append(row_index + 1)
            continue

        region_found = identify_region(label)
        state_found = identify_state(label)
        sector_found = identify_sector(label)

        # Region heading.
        if region_found and not has_measurements:

            current_region = region_found
            current_state = None
            current_sector = None

            ignored_context_rows.append(row_index + 1)
            continue

        # State heading.
        if state_found and not has_measurements:

            current_state = state_found
            current_sector = None

            ignored_context_rows.append(row_index + 1)
            continue

        # Sector heading.
        if sector_found:

            current_sector = sector_found

            if not has_measurements:

                ignored_context_rows.append(row_index + 1)
                continue

        if not has_measurements:

            ignored_context_rows.append(row_index + 1)
            continue

        record_region = region_found or current_region
        record_state = state_found or current_state

        if region_found:
            record_state = None

        record_sector = sector_found or current_sector

        record_type = classify_record(
            label=label,
            fuel=fuel,
            region=record_region,
            state_found=state_found,
            sector_found=sector_found
        )

        record = {
            "reporting_period": reporting_period,
            "region": record_region,
            "state": record_state,
            "sector": record_sector,
            "record_name": label,
            "fuel_category": fuel or None,
            "record_type": record_type,
            "source_file": input_file.name,
            "excel_row_number": row_index + 1
        }

        record.update(numeric_values)

        records.append(record)

    if not records:

        raise RuntimeError(
            "No numeric generation records were identified."
        )

    return pd.DataFrame(records), ignored_context_rows


# ============================================================
# 9. LOAD LATEST VALID WORKBOOK
# ============================================================

def load_latest_valid_workbook():

    candidates = discover_monthly_workbooks()
    failures = []

    print("\nDISCOVERED MONTHLY REPORTS")
    print("-" * 70)

    for period, path in candidates:
        print(f"{period}: {path.name}")

    for filename_period, path in candidates:

        print("\nTrying workbook:", path.name)

        try:

            df = pd.read_excel(
                path,
                header=None
            )

            if df.empty:
                raise ValueError("Workbook is empty.")

            if df.shape[1] < 27:

                raise ValueError(
                    f"Expected at least 27 columns; "
                    f"found {df.shape[1]}."
                )

            heading_period = detect_reporting_period(df)

            if heading_period is None:

                raise ValueError(
                    "Reporting period not found in workbook heading."
                )

            if heading_period != filename_period:

                raise ValueError(
                    f"Filename period {filename_period} "
                    f"does not match workbook period {heading_period}."
                )

            records, ignored_rows = process_workbook(
                df,
                heading_period,
                path
            )

            print("Selected workbook:", path.name)
            print("Reporting period:", heading_period)

            return (
                path,
                df,
                heading_period,
                records,
                ignored_rows
            )

        except Exception as error:

            failures.append(
                f"{path.name}: {error}"
            )

            print("Rejected:", error)

    raise RuntimeError(
        "No valid monthly workbook could be processed:\n"
        + "\n".join(failures)
    )


# ============================================================
# 10. DATA QUALITY REPORT
# ============================================================

def create_quality_report(
    df,
    records,
    ignored_rows,
    reporting_period,
    input_file
):

    duplicate_columns = [
        "reporting_period",
        "region",
        "state",
        "sector",
        "record_name",
        "fuel_category",
        "record_type"
    ]

    duplicate_count = int(
        records.duplicated(
            subset=duplicate_columns
        ).sum()
    )

    exact_duplicate_count = int(
        records.duplicated().sum()
    )

    return {

        "project": "GridPulse India",

        "publisher": (
            "Central Electricity Authority / "
            "National Power Portal"
        ),

        "dataset": "NPP Monthly Actual Generation Detail",

        "source_file": input_file.name,

        "reporting_period": reporting_period,

        "processed_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "source_status": (
            "Downloaded published workbook. "
            "Reporting period verified against workbook heading."
        ),

        "validation": {

            "status": "passed",

            "filename_period_matches_heading": True,

            "minimum_column_structure_valid": (
                len(df.columns) >= 27
            ),

            "records_extracted": (
                len(records) > 0
            )
        },

        "original_workbook_rows": int(len(df)),

        "original_workbook_columns": int(len(df.columns)),

        "structured_record_count": int(len(records)),

        "ignored_context_row_count": len(ignored_rows),

        "record_type_counts": {
            str(key): int(value)
            for key, value in (
                records["record_type"].value_counts().items()
            )
        },

        "records_by_state": int(
            records["state"].notna().sum()
        ),

        "records_by_region": int(
            records["region"].notna().sum()
        ),

        "missing_state_records": int(
            records["state"].isna().sum()
        ),

        "missing_region_records": int(
            records["region"].isna().sum()
        ),

        "duplicate_records": duplicate_count,

        "exact_duplicate_records": exact_duplicate_count,

        "duplicate_check_columns": duplicate_columns,

        "ignored_excel_rows": ignored_rows,

        "measurement_units": {
            "generation": "GWh",
            "capacity": "MW",
            "plant_load_factor": "%"
        },

        "numeric_columns": NUMERIC_FIELDS,

        "important_notes": [

            "All identified numeric rows are preserved.",

            "Duplicate checking includes fuel category.",

            "No records are automatically deleted.",

            "Plant candidates require further validation.",

            "Company and fuel records are kept separate.",

            "Sector summaries are not individual plants.",

            "Aggregate totals must not be added to plant records.",

            "Monthly and cumulative generation are separate.",

            "Program and actual generation are separate.",

            "Monthly report data is not a daily time series.",

            "Reporting period was checked against workbook heading."
        ]
    }


# ============================================================
# 11. SAFE OUTPUT WRITING
# ============================================================

def write_csv_atomically(df, output_path):

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = output_path.with_name(
        output_path.stem + ".tmp" + output_path.suffix
    )

    df.to_csv(
        temporary_path,
        index=False,
        encoding="utf-8-sig"
    )

    os.replace(
        temporary_path,
        output_path
    )


def write_json_atomically(data, output_path):

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = output_path.with_name(
        output_path.stem + ".tmp" + output_path.suffix
    )

    with temporary_path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    os.replace(
        temporary_path,
        output_path
    )


def save_outputs(records, report):

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    CATALOGUE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    all_file = (
        PROCESSED_DIR
        / "npp_monthly_generation_all.csv"
    )

    plant_file = (
        PROCESSED_DIR
        / "npp_monthly_generation_plant_candidates.csv"
    )

    summary_file = (
        PROCESSED_DIR
        / "npp_monthly_generation_summaries.csv"
    )

    report_file = (
        CATALOGUE_DIR
        / "npp_monthly_generation_quality.json"
    )

    plant_candidates = records[
        records["record_type"] == "plant_candidate"
    ].copy()

    summaries = records[
        records["record_type"] != "plant_candidate"
    ].copy()

    write_csv_atomically(records, all_file)
    write_csv_atomically(plant_candidates, plant_file)
    write_csv_atomically(summaries, summary_file)
    write_json_atomically(report, report_file)

    return {
        "all_records": all_file,
        "plant_candidates": plant_file,
        "summaries": summary_file,
        "quality_report": report_file
    }


# ============================================================
# 12. MAIN EXECUTION
# ============================================================

def main():

    print("=" * 70)
    print("GRIDPULSE INDIA - NPP MONTHLY GENERATION PROCESSING")
    print("=" * 70)

    (
        input_file,
        df,
        reporting_period,
        records,
        ignored_rows
    ) = load_latest_valid_workbook()

    print("\nSELECTED SOURCE")
    print("-" * 70)

    print("File:", input_file.name)
    print("Workbook shape:", df.shape)
    print("Reporting period:", reporting_period)

    report = create_quality_report(
        df,
        records,
        ignored_rows,
        reporting_period,
        input_file
    )

    outputs = save_outputs(
        records,
        report
    )

    print("\nRECORD CLASSIFICATION")
    print("-" * 70)

    print(
        records["record_type"]
        .value_counts()
        .to_string()
    )

    print("\nGEOGRAPHY CHECK")
    print("-" * 70)

    print(
        "Records with region:",
        records["region"].notna().sum()
    )

    print(
        "Records with state:",
        records["state"].notna().sum()
    )

    print(
        "Records without region:",
        records["region"].isna().sum()
    )

    print(
        "Records without state:",
        records["state"].isna().sum()
    )

    print("\nDATA QUALITY")
    print("-" * 70)

    print(
        "Duplicate records:",
        report["duplicate_records"]
    )

    print(
        "Exact duplicate records:",
        report["exact_duplicate_records"]
    )

    print(
        "Ignored context rows:",
        report["ignored_context_row_count"]
    )

    print("\nSAMPLE PLANT CANDIDATES")
    print("-" * 70)

    sample_columns = [
        "region",
        "state",
        "sector",
        "record_name",
        "fuel_category",
        "monthly_actual_generation_gwh",
        "cumulative_actual_generation_gwh"
    ]

    print(
        records[
            records["record_type"] == "plant_candidate"
        ][sample_columns]
        .head(10)
        .to_string(index=False)
    )

    print("\nOUTPUT FILES")
    print("-" * 70)

    for name, path in outputs.items():
        print(f"{name}: {path}")

    print("\nMonthly NPP generation processing completed.")
    print("Original Excel workbook was not modified.")


if __name__ == "__main__":

    try:
        main()

    except (
        FileNotFoundError,
        ValueError,
        RuntimeError,
        OSError
    ) as error:

        print(f"\nPROCESSING ERROR: {error}")
        raise
