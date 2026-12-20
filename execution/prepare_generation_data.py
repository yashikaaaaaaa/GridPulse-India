
from pathlib import Path
import json
import pandas as pd


# ============================================================
# 1. PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "power_generation_jan_2024.xlsx"
)

OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

CLASSIFIED_FILE = OUTPUT_DIR / "generation_classified.csv"
PLANT_FILE = OUTPUT_DIR / "generation_plant_candidates.csv"
REPORT_FILE = OUTPUT_DIR / "generation_quality_report.json"


# ============================================================
# 2. LOAD ORIGINAL DATASET
# ============================================================

def load_data():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Original dataset not found: {INPUT_FILE}"
        )

    df = pd.read_excel(INPUT_FILE)

    required_columns = [
        "Sector Category",
        "Category",
        "Stations",
        "Regions",
        "State"
    ]

    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Required columns are missing: {missing}"
        )

    return df


# ============================================================
# 3. CLASSIFY DATA RECORDS
# ============================================================

def classify_record(row):

    category = row["Category"]
    station = row["Stations"]

    category = (
        ""
        if pd.isna(category)
        else str(category).strip().casefold()
    )

    station_missing = (
        pd.isna(station)
        or str(station).strip() == ""
    )

    # Type 1: Aggregate records
    if category == "total":
        return "aggregate_total"

    # Type 2: Possible individual plant/entity records
    if station_missing:
        return "possible_plant_or_entity"

    # Type 3: Grouped/fuel-level detail records
    return "grouped_detail"


# ============================================================
# 4. IDENTIFY RELEVANT NUMERIC MEASUREMENTS
# ============================================================

def identify_measure_columns(df):

    measure_columns = []

    for column in df.columns:

        name = str(column).casefold()

        is_measure = any(
            word in name
            for word in [
                "actual",
                "program",
                "monitored capacity"
            ]
        )

        is_percentage_or_factor = any(
            word in name
            for word in [
                "%",
                "percent",
                "percentage",
                "plant load factor",
                "plf"
            ]
        )

        if is_measure and not is_percentage_or_factor:
            measure_columns.append(column)

    return measure_columns


# ============================================================
# 5. PREPARE A SEPARATE PROCESSED COPY
# ============================================================

def prepare_dataset(df):

    processed = df.copy()

    processed["record_type"] = processed.apply(
        classify_record,
        axis=1
    )

    measure_columns = identify_measure_columns(processed)

    if not measure_columns:
        raise ValueError(
            "No generation measurement columns were identified."
        )

    invalid_numeric_values = {}

    # Convert measurements only in the processed copy.
    for column in measure_columns:

        original = processed[column]

        converted = pd.to_numeric(
            original,
            errors="coerce"
        )

        invalid_count = int(
            (original.notna() & converted.isna()).sum()
        )

        invalid_numeric_values[column] = invalid_count

        processed[column] = converted

    return processed, measure_columns, invalid_numeric_values


# ============================================================
# 6. CREATE DATA QUALITY REPORT
# ============================================================

def create_quality_report(
    original,
    processed,
    measure_columns,
    invalid_numeric_values
):

    classification_counts = {
        str(key): int(value)
        for key, value in (
            processed["record_type"]
            .value_counts(dropna=False)
            .items()
        )
    }

    missing_values = {
        str(column): int(count)
        for column, count in (
            original.isna().sum().items()
        )
        if count > 0
    }

    duplicate_rows = int(
        original.duplicated().sum()
    )

    report = {
        "project": "GridPulse India",
        "dataset": INPUT_FILE.name,
        "publisher": (
            "Government electricity data / OGD source"
        ),
        "reporting_period": (
            "January 2024; cumulative April 2023 "
            "to January 2024 figures"
        ),
        "original_record_count": int(len(original)),
        "processed_record_count": int(len(processed)),
        "original_column_count": int(len(original.columns)),

        "classification_counts": classification_counts,

        "missing_values": missing_values,

        "duplicate_full_rows": duplicate_rows,

        "numeric_measure_columns": [
            str(column)
            for column in measure_columns
        ],

        "invalid_numeric_values": invalid_numeric_values,

        "processing_actions": [
            "Created a separate processed copy.",
            "Added a preliminary record_type column.",
            "Converted selected measurement columns to numeric.",
            "Preserved aggregate records.",
            "Preserved missing values.",
            "Did not delete original records."
        ],

        "classification_definitions": {
            "aggregate_total": (
                "Category is exactly Total."
            ),
            "possible_plant_or_entity": (
                "Stations is blank and Category is not Total. "
                "Requires further verification."
            ),
            "grouped_detail": (
                "Stations contains a value and Category is not Total."
            )
        },

        "limitations": [
            "January 2024 is a single monthly snapshot.",
            "Cumulative figures are not independent monthly observations.",
            "Plant candidate classifications are preliminary.",
            "This dataset alone is insufficient for a reliable "
            "electricity demand forecasting model.",
            "Aggregate and detail records must be handled separately "
            "to prevent double-counting."
        ]
    }

    return report


# ============================================================
# 7. SAVE PROCESSED DATA AND REPORT
# ============================================================

def save_outputs(processed, report):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Save every record with its preliminary classification.
    processed.to_csv(
        CLASSIFIED_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    # Save only possible plant/entity candidates.
    plant_candidates = processed[
        processed["record_type"]
        == "possible_plant_or_entity"
    ].copy()

    plant_candidates.to_csv(
        PLANT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    # Save data-quality report.
    with REPORT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    return plant_candidates


# ============================================================
# 8. MAIN EXECUTION
# ============================================================

def main():

    print("=" * 65)
    print("GRIDPULSE INDIA - DATA PREPARATION")
    print("=" * 65)

    original = load_data()

    print(f"\nOriginal records: {len(original)}")
    print(f"Original columns: {len(original.columns)}")

    processed, measure_columns, invalid_values = (
        prepare_dataset(original)
    )

    report = create_quality_report(
        original,
        processed,
        measure_columns,
        invalid_values
    )

    plant_candidates = save_outputs(
        processed,
        report
    )

    print("\nRECORD CLASSIFICATION")
    print("-" * 65)

    for record_type, count in (
        processed["record_type"]
        .value_counts()
        .items()
    ):
        print(f"{record_type}: {count}")

    print("\nNUMERIC MEASUREMENTS")
    print("-" * 65)

    for column in measure_columns:
        print(f"- {column}")

    print("\nOUTPUT FILES")
    print("-" * 65)

    print(f"All classified records: {CLASSIFIED_FILE}")
    print(f"Plant candidates: {PLANT_FILE}")
    print(f"Quality report: {REPORT_FILE}")

    print("\nFINAL CHECK")
    print("-" * 65)

    print(f"Original records: {len(original)}")
    print(f"Processed records: {len(processed)}")
    print(f"Plant candidates: {len(plant_candidates)}")

    assert len(original) == len(processed), (
        "Record count changed unexpectedly."
    )

    print("\nData preparation completed successfully.")
    print("Original Excel file was not modified.")


if __name__ == "__main__":
    try:
        main()

    except (FileNotFoundError, ValueError, OSError) as error:
        print(f"\nERROR: {error}")
