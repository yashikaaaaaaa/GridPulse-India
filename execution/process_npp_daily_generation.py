
import json
import re
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


# =========================================================
# 1. PROJECT PATHS AND CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
OUTPUT_DIR = BASE_DIR / "data" / "processed"
CATALOGUE_DIR = BASE_DIR / "data" / "catalogue"

SHEET_NAME = "OPM1_2"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CATALOGUE_DIR.mkdir(parents=True, exist_ok=True)

STATION_PATH = OUTPUT_DIR / "npp_daily_generation_stations.csv"
UNIT_PATH = OUTPUT_DIR / "npp_daily_generation_units.csv"
AGGREGATE_PATH = OUTPUT_DIR / "npp_daily_generation_aggregates.csv"
QUALITY_PATH = CATALOGUE_DIR / "npp_daily_generation_quality.json"


# =========================================================
# 2. AUTOMATIC SOURCE WORKBOOK DISCOVERY
# =========================================================

def discover_latest_workbook():

    pattern = re.compile(
        r"^npp_daily_generation_detail_dgr2_(\d{2}-\d{2}-\d{4})\.xlsx?$",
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

    candidates.sort(key=lambda item: item[0], reverse=True)

    if not candidates:
        raise FileNotFoundError(
            f"No correctly named NPP DGR2 workbook found in {RAW_DIR}"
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

            if data.empty or len(data) <= 5:
                rejected.append(
                    f"{file_path.name}: insufficient data"
                )
                continue

            print("Selected source workbook:", file_path.name)
            print("Reporting date:", report_date.isoformat())

            return file_path, report_date.isoformat(), data

        except Exception as error:
            rejected.append(f"{file_path.name}: {error}")

    raise ValueError(
        "No valid NPP DGR2 workbook could be loaded:\n"
        + "\n".join(rejected)
    )


# =========================================================
# 3. HELPER FUNCTIONS
# =========================================================

def clean_text(value):

    if pd.isna(value):
        return None

    value = str(value).strip()

    if not value or value.lower() == "nan":
        return None

    return value


def number(value):

    result = pd.to_numeric(value, errors="coerce")

    if pd.isna(result):
        return None

    return float(result)


def date_value(value):

    if pd.isna(value):
        return None

    result = pd.to_datetime(
        value,
        errors="coerce",
        dayfirst=True,
    )

    if pd.isna(result):
        return None

    return result.isoformat()


def next_nonempty_label(data, current_index):

    for next_index in range(current_index + 1, len(data)):

        label = clean_text(data.iloc[next_index, 0])

        if label:
            return label.upper()

    return None


def common_fields(row, excel_row):

    return {
        "reporting_date": REPORT_DATE,
        "region": current_region,
        "state": current_state,
        "sector": current_sector,
        "generation_type": current_type,
        "monitored_capacity_mw": number(row[7]),
        "today_program_mu": number(row[8]),
        "today_actual_mu": number(row[9]),
        "fy_program_mu": number(row[10]),
        "fy_actual_mu": number(row[11]),
        "coal_stock_days": number(row[12]),
        "capacity_under_outage_mw": number(row[13]),
        "outage_date": date_value(row[14]),
        "expected_sync_date": date_value(row[16]),
        "remarks": clean_text(row[17]),
        "source_file": SOURCE_FILE.name,
        "source_excel_row": excel_row,
    }


def duplicate_count(data, columns):

    if data.empty:
        return 0

    return int(data.duplicated(subset=columns).sum())


def save_csv_safely(data, destination):

    temporary_path = destination.with_name(
        destination.stem + ".tmp" + destination.suffix
    )

    data.to_csv(temporary_path, index=False)

    if not temporary_path.exists() or temporary_path.stat().st_size == 0:
        raise ValueError(
            f"Temporary CSV validation failed: {destination.name}"
        )

    os.replace(temporary_path, destination)


# =========================================================
# 4. DISCOVER AND LOAD THE LATEST VALID WORKBOOK
# =========================================================

print("=" * 70)
print("GRIDPULSE INDIA - NPP DAILY GENERATION PROCESSOR")
print("=" * 70)

SOURCE_FILE, REPORT_DATE, df = discover_latest_workbook()

print("\nSource workbook loaded successfully.")
print("Original dimensions:", df.shape)
print("Source sheet:", SHEET_NAME)


# =========================================================
# 5. INITIALISE HIERARCHY AND OUTPUT RECORDS
# =========================================================

current_region = None
current_state = None
current_sector = None
current_type = None
current_station = None

stations = []
units = []
aggregates = []

unclassified_rows = 0
units_without_station = 0


# =========================================================
# 6. CLASSIFY EACH WORKBOOK ROW
# =========================================================

for index, row in df.iterrows():

    if index < 5:
        continue

    label = clean_text(row[0])

    if not label:
        continue

    upper_label = label.upper()
    next_label = next_nonempty_label(df, index)

    if next_label == "REGION TOTAL":

        current_region = label
        current_state = None
        current_sector = None
        current_type = None
        current_station = None

        continue

    if next_label == "STATE TOTAL":

        current_state = label
        current_sector = None
        current_type = None
        current_station = None

        continue

    if upper_label in {"REGION TOTAL", "STATE TOTAL"}:

        record = common_fields(row, index + 1)

        record["record_type"] = (
            "region_total"
            if upper_label == "REGION TOTAL"
            else "state_total"
        )

        record["record_name"] = label

        aggregates.append(record)
        current_station = None

        continue

    if upper_label == "SECTOR:":

        current_sector = clean_text(row[4])
        current_type = None
        current_station = None

        record = common_fields(row, index + 1)

        record["record_type"] = "sector_summary"
        record["record_name"] = current_sector

        aggregates.append(record)

        continue

    if upper_label == "TYPE:":

        current_type = clean_text(row[4])
        current_station = None

        record = common_fields(row, index + 1)

        record["record_type"] = "generation_type_summary"
        record["record_name"] = current_type

        aggregates.append(record)

        continue

    if upper_label == "UNIT":

        record = common_fields(row, index + 1)

        record["record_type"] = "unit"
        record["station_name"] = current_station
        record["unit_number"] = number(row[2])
        record["unit_status_indicator"] = clean_text(row[5])

        if current_station is None:
            units_without_station += 1

        units.append(record)

        continue

    capacity = number(row[7])

    if capacity is not None:

        current_station = label

        record = common_fields(row, index + 1)

        record["record_type"] = "station_candidate"
        record["station_name"] = label

        stations.append(record)

        continue

    unclassified_rows += 1


# =========================================================
# 7. CONVERT RECORDS TO DATAFRAMES
# =========================================================

station_df = pd.DataFrame(stations)
unit_df = pd.DataFrame(units)
aggregate_df = pd.DataFrame(aggregates)


# =========================================================
# 8. VALIDATE PROCESSED RECORDS
# =========================================================

if station_df.empty:
    raise ValueError(
        "No station candidates extracted. "
        "Existing processed files have not been replaced."
    )

for name, data in [
    ("station", station_df),
    ("unit", unit_df),
    ("aggregate", aggregate_df),
]:

    if not data.empty:
        if not data["reporting_date"].eq(REPORT_DATE).all():
            raise ValueError(
                f"{name} records contain inconsistent reporting dates."
            )

print("\nRecord validation passed.")


# =========================================================
# 9. DUPLICATE CHECKS
# =========================================================

station_duplicates = duplicate_count(
    station_df,
    [
        "reporting_date",
        "region",
        "state",
        "sector",
        "generation_type",
        "station_name",
    ],
)

unit_duplicates = duplicate_count(
    unit_df,
    [
        "reporting_date",
        "region",
        "state",
        "sector",
        "generation_type",
        "station_name",
        "unit_number",
    ],
)


# =========================================================
# 10. GENERATE QUALITY REPORT
# =========================================================

quality_report = {
    "dataset": "NPP Daily Generation Detail",
    "publisher": "Central Electricity Authority / National Power Portal",
    "reporting_date": REPORT_DATE,
    "source_file": SOURCE_FILE.name,
    "source_sheet": SHEET_NAME,
    "source_directory": str(RAW_DIR),
    "processed_at_utc": datetime.now(timezone.utc).isoformat(),
    "original_rows": int(len(df)),
    "original_columns": int(len(df.columns)),
    "processed_records": {
        "station_candidates": len(station_df),
        "unit_records": len(unit_df),
        "aggregate_records": len(aggregate_df),
    },
    "aggregate_record_types": (
        aggregate_df["record_type"].value_counts().to_dict()
        if not aggregate_df.empty
        else {}
    ),
    "unclassified_nonempty_rows": unclassified_rows,
    "units_without_parent_station": units_without_station,
    "duplicate_candidates": {
        "stations": station_duplicates,
        "units": unit_duplicates,
    },
    "missing_values": {
        "station_records": int(station_df.isna().sum().sum()),
        "unit_records": int(unit_df.isna().sum().sum()),
        "aggregate_records": int(aggregate_df.isna().sum().sum()),
    },
    "validation": {
        "status": "passed",
        "station_records_present": True,
        "reporting_date_consistent": True,
    },
    "notes": [
        "Source workbook selected automatically from available DGR2 reports.",
        "Reporting date is extracted from the source filename.",
        "Date cells are parsed using day-first interpretation.",
        "Station candidates are identified using workbook hierarchy and capacity.",
        "Station and unit generation must not be added together.",
        "Aggregate records are retained separately.",
        "Duplicate candidates are reported but not deleted.",
        "Original workbook is preserved.",
        "Existing processed CSVs are replaced only after record validation.",
    ],
}


# =========================================================
# 11. SAVE PROCESSED DATASETS SAFELY
# =========================================================

save_csv_safely(station_df, STATION_PATH)
save_csv_safely(unit_df, UNIT_PATH)
save_csv_safely(aggregate_df, AGGREGATE_PATH)

quality_temp_path = QUALITY_PATH.with_name(
    QUALITY_PATH.stem + ".tmp" + QUALITY_PATH.suffix
)

with open(quality_temp_path, "w", encoding="utf-8") as file:

    json.dump(
        quality_report,
        file,
        indent=4,
        ensure_ascii=False,
    )

os.replace(quality_temp_path, QUALITY_PATH)


# =========================================================
# 12. DISPLAY PROCESSING SUMMARY
# =========================================================

print("\nPROCESSING COMPLETED")
print("-" * 70)

print("Selected report date:", REPORT_DATE)
print("Selected source:", SOURCE_FILE.name)

print("\nProcessed records:")
print("Station candidates:", len(station_df))
print("Unit records:", len(unit_df))
print("Aggregate records:", len(aggregate_df))

print("\nDuplicate candidates:")
print("Stations:", station_duplicates)
print("Units:", unit_duplicates)

print("\nUnits without parent station:", units_without_station)

print("\nOUTPUT FILES")
print(STATION_PATH)
print(UNIT_PATH)
print(AGGREGATE_PATH)
print(QUALITY_PATH)

print("\nGRIDPULSE DAILY GENERATION PROCESSING FINISHED")
