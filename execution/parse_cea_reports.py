
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import re
import tempfile

import pandas as pd


# ============================================================
# 1. PROJECT PATHS AND REPORT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PROCESSED = ROOT / "data" / "processed"
CATALOGUE = ROOT / "data" / "catalogue"

REPORT_CONFIG = {
    "energy": {
        "unit": "MU",
        "metrics": [
            "energy_requirement_current",
            "energy_supplied_current",
            "energy_not_supplied_current",
            "energy_shortage_percentage_current",
            "energy_requirement_ytd",
            "energy_supplied_ytd",
            "energy_not_supplied_ytd",
            "energy_shortage_percentage_ytd"
        ]
    },

    "peak": {
        "unit": "MW",
        "metrics": [
            "peak_demand_current",
            "peak_met_current",
            "peak_demand_not_met_current",
            "peak_shortage_percentage_current",
            "peak_demand_ytd",
            "peak_met_ytd",
            "peak_demand_not_met_ytd",
            "peak_shortage_percentage_ytd"
        ]
    }
}


# ============================================================
# 2. DYNAMICALLY DISCOVER LATEST EXTRACTED REPORT
# ============================================================

def discover_latest_report(report_type):

    pattern = re.compile(
        rf"^cea_{report_type}_(\d{{4}}-\d{{2}})_extracted\.json$",
        re.IGNORECASE
    )

    candidates = []

    for file_path in PROCESSED.glob("*.json"):

        match = pattern.match(file_path.name)

        if not match:
            continue

        filename_month = match.group(1)

        try:
            year, month = map(int, filename_month.split("-"))

            if not 1 <= month <= 12:
                continue

            candidates.append(
                (filename_month, file_path)
            )

        except ValueError:
            continue

    candidates.sort(
        key=lambda item: item[0],
        reverse=True
    )

    if not candidates:
        raise FileNotFoundError(
            f"No extracted CEA {report_type} reports found "
            f"in {PROCESSED}"
        )

    rejected_candidates = []

    for filename_month, file_path in candidates:

        try:
            with file_path.open(
                "r",
                encoding="utf-8"
            ) as file:
                payload = json.load(file)

            if not isinstance(payload, dict):
                raise ValueError("JSON root must be an object.")

            payload_month = str(
                payload.get("reporting_month", "")
            ).strip()

            if payload_month != filename_month:
                raise ValueError(
                    f"Filename month {filename_month} does not "
                    f"match JSON reporting month {payload_month}."
                )

            if not isinstance(payload.get("pages"), list):
                raise ValueError(
                    "JSON does not contain a valid pages list."
                )

            return file_path, payload, rejected_candidates

        except (
            OSError,
            json.JSONDecodeError,
            ValueError
        ) as error:

            rejected_candidates.append({
                "file": file_path.name,
                "reason": str(error)
            })

            print(
                f"Skipping invalid report: {file_path.name}"
            )
            print(f"Reason: {error}")

    raise RuntimeError(
        f"No valid extracted CEA {report_type} report found."
    )


# ============================================================
# 3. STANDARDISE GEOGRAPHY NAMES
# ============================================================

def normalize_geography_name(name):

    name = re.sub(
        r"\s*\((?:#+|\*)\)\s*$",
        "",
        name
    ).strip()

    aliases = {
        "andaman- nicobar": "Andaman and Nicobar Islands",
        "andaman-nicobar": "Andaman and Nicobar Islands",
        "andaman and nicobar": "Andaman and Nicobar Islands",

        "keralam": "Kerala",

        "ut of j&k and ladakh":
            "Jammu and Kashmir and Ladakh (combined)",

        "dadra & nagar haveli and daman & diu":
            "Dadra and Nagar Haveli and Daman and Diu"
    }

    return aliases.get(name.casefold(), name)


# ============================================================
# 4. EXTRACT ENGLISH GEOGRAPHY NAMES
# ============================================================

def extract_geography_names(cell):

    if cell is None:
        return []

    names = []

    for line in str(cell).splitlines():

        line = line.strip()

        if not line:
            continue

        if "/" in line:

            name = line.rsplit("/", 1)[1].strip()

            if not name:
                continue

        elif re.search(r"[A-Za-z]", line):

            name = line.strip()

        else:
            continue

        if not name.strip():
            continue

        name = normalize_geography_name(name)

        if name.casefold() in {
            "state",
            "system",
            "region"
        }:
            continue

        names.append(name)

    return names


# ============================================================
# 5. EXTRACT NUMERICAL VALUES
# ============================================================

def extract_numbers(cell):

    if cell is None:
        return []

    tokens = re.findall(
        r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?",
        str(cell)
    )

    numbers = []

    for token in tokens:

        cleaned = token.replace(",", "")

        try:
            numbers.append(float(cleaned))

        except ValueError:
            numbers.append(None)

    return numbers


# ============================================================
# 6. CLASSIFY GEOGRAPHY TYPE
# ============================================================

def identify_geography_type(name):

    cleaned = name.casefold().strip()

    if cleaned == "all india":
        return "national_total"

    if "region" in cleaned:
        return "region_total"

    if cleaned == "dvc":
        return "utility_or_entity"

    if cleaned == "jammu and kashmir and ladakh (combined)":
        return "combined_ut_group"

    return "state_or_ut"


# ============================================================
# 7. IDENTIFY CUMULATIVE PERIOD
# ============================================================

def get_cumulative_period(report_month):

    year, month = map(
        int,
        report_month.split("-")
    )

    financial_year_start = (
        year if month >= 4 else year - 1
    )

    month_name = pd.Timestamp(
        year=year,
        month=month,
        day=1
    ).strftime("%B")

    return (
        f"April {financial_year_start} "
        f"to {month_name} {year}"
    )


# ============================================================
# 8. PARSE ONE CEA REPORT
# ============================================================

def parse_report(report_type, config):

    input_file, payload, rejected_candidates = (
        discover_latest_report(report_type)
    )

    report_month = payload["reporting_month"]

    metrics = config["metrics"]

    records = []
    warnings = []
    ignored_header_rows = 0

    print(f"\nSelected input: {input_file.name}")

    for page in payload.get("pages", []):

        for table_number, table in enumerate(
            page.get("tables", []),
            start=1
        ):

            for row_number, row in enumerate(
                table,
                start=1
            ):

                if not isinstance(row, list) or len(row) < 9:
                    continue

                first_cell = (
                    ""
                    if row[0] is None
                    else str(row[0]).casefold()
                )

                if (
                    "report" in first_cell
                    or "figures in" in first_cell
                ):
                    ignored_header_rows += 1
                    continue

                names = extract_geography_names(row[0])

                if not names:
                    continue

                values_by_column = {}

                for column_index, metric in enumerate(
                    metrics,
                    start=1
                ):

                    values = extract_numbers(
                        row[column_index]
                    )

                    values_by_column[metric] = values

                lengths = {
                    len(values)
                    for values in values_by_column.values()
                }

                if lengths != {len(names)}:

                    warnings.append({
                        "page": page.get("page_number"),
                        "table": table_number,
                        "row": row_number,
                        "geography_count": len(names),
                        "column_value_counts": {
                            key: len(value)
                            for key, value in values_by_column.items()
                        },
                        "reason": (
                            "Geography and numeric values "
                            "could not be aligned."
                        )
                    })

                    continue

                for index, geography in enumerate(names):

                    record = {
                        "geography": geography,

                        "geography_type": (
                            identify_geography_type(geography)
                        ),

                        "reporting_month": report_month,

                        "cumulative_period": (
                            get_cumulative_period(report_month)
                        ),

                        "source_dataset": (
                            f"cea_power_supply_{report_type}"
                        ),

                        "source_publisher": (
                            "Central Electricity Authority"
                        ),

                        "measurement_unit": config["unit"]
                    }

                    for metric, values in values_by_column.items():
                        record[metric] = values[index]

                    records.append(record)

    if not records:
        raise RuntimeError(
            f"No valid records extracted from {report_type} "
            f"report {input_file.name}."
        )

    df = pd.DataFrame(records)

    duplicate_count = int(
        df.duplicated(
            subset=["geography", "reporting_month"]
        ).sum()
    )

    if duplicate_count:
        warnings.append({
            "reason": "Duplicate geography records found.",
            "duplicate_count": duplicate_count
        })

    result = {
        "report_type": report_type,
        "input_file": str(input_file.relative_to(ROOT)),
        "reporting_month": report_month,
        "unit": config["unit"],
        "record_count": len(df),
        "duplicate_geography_records": duplicate_count,
        "ignored_header_rows": ignored_header_rows,
        "rejected_candidate_files": rejected_candidates,
        "unparsed_table_rows": warnings,
        "output_file": (
            f"data/processed/cea_{report_type}_{report_month}.csv"
        )
    }

    print(f"\n{report_type.upper()} REPORT")
    print("-" * 65)

    print(f"Reporting month: {report_month}")
    print(f"Unit: {config['unit']}")
    print(f"Structured records: {len(df)}")
    print(f"Duplicate records: {duplicate_count}")
    print(f"Ignored header rows: {ignored_header_rows}")
    print(f"Rows requiring review: {len(warnings)}")

    return df, result


# ============================================================
# 9. SAFELY WRITE OUTPUT FILES
# ============================================================

def stage_csv(dataframe, destination):

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            suffix=".tmp",
            prefix=destination.stem + "_",
            dir=destination.parent,
            delete=False
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            dataframe.to_csv(
                temporary_file,
                index=False
            )

        return temporary_path

    except Exception:

        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

        raise


def stage_json(payload, destination):

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".tmp",
            prefix=destination.stem + "_",
            dir=destination.parent,
            delete=False
        ) as temporary_file:

            temporary_path = Path(temporary_file.name)

            json.dump(
                payload,
                temporary_file,
                indent=4,
                ensure_ascii=False
            )

        return temporary_path

    except Exception:

        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

        raise


# ============================================================
# 10. PROCESS BOTH REPORTS
# ============================================================

def main():

    print("=" * 65)
    print("GRIDPULSE INDIA - DYNAMIC CEA REPORT STRUCTURING")
    print("=" * 65)

    PROCESSED.mkdir(
        parents=True,
        exist_ok=True
    )

    CATALOGUE.mkdir(
        parents=True,
        exist_ok=True
    )

    results = {}
    dataframes = {}
    report_months = set()

    for report_type, config in REPORT_CONFIG.items():

        df, report = parse_report(
            report_type,
            config
        )

        results[report_type] = report
        dataframes[report_type] = df

        report_months.add(
            report["reporting_month"]
        )

    # Both reports must belong to the same month.
    if len(report_months) != 1:

        raise ValueError(
            "Energy and Peak reporting months differ. "
            f"Found: {sorted(report_months)}. "
            "No output files have been replaced."
        )

    report_month = next(iter(report_months))

    # --------------------------------------------------------
    # 11. PREPARE ENERGY DATA
    # --------------------------------------------------------

    energy = dataframes["energy"].drop(
        columns=[
            "measurement_unit",
            "source_dataset",
            "source_publisher"
        ],
        errors="ignore"
    ).copy()

    # --------------------------------------------------------
    # 12. PREPARE PEAK DATA
    # --------------------------------------------------------

    peak = dataframes["peak"].drop(
        columns=[
            "measurement_unit",
            "source_dataset",
            "source_publisher"
        ],
        errors="ignore"
    ).copy()

    # --------------------------------------------------------
    # 13. SAFELY MERGE BOTH REPORTS
    # --------------------------------------------------------

    merge_keys = [
        "geography",
        "geography_type",
        "reporting_month",
        "cumulative_period"
    ]

    combined = pd.merge(
        energy,
        peak,
        on=merge_keys,
        how="outer",
        validate="one_to_one",
        indicator=True
    )

    combined["merge_status"] = (
        combined["_merge"].astype(str)
    )

    combined.drop(
        columns=["_merge"],
        inplace=True
    )

    # --------------------------------------------------------
    # 14. PREPARE QUALITY REPORT
    # --------------------------------------------------------

    combined_file = (
        PROCESSED
        / f"cea_combined_{report_month}.csv"
    )

    quality_file = (
        CATALOGUE
        / "cea_parsing_quality.json"
    )

    quality_report = {
        "project": "GridPulse India",

        "source": "Central Electricity Authority",

        "reporting_month": report_month,

        "processed_at_utc": (
            datetime.now(timezone.utc).isoformat()
        ),

        "processing_status": "passed",

        "reports": results,

        "combined_record_count": len(combined),

        "combined_file": str(
            combined_file.relative_to(ROOT)
        ),

        "geography_type_counts": {
            str(key): int(value)
            for key, value in (
                combined["geography_type"]
                .value_counts(dropna=False)
                .items()
            )
        },

        "merge_status_counts": {
            str(key): int(value)
            for key, value in (
                combined["merge_status"]
                .value_counts(dropna=False)
                .items()
            )
        },

        "important_notes": [
            "CEA files are published reports, not live grid telemetry.",
            "Energy measurements are in MU.",
            "Peak measurements are in MW.",
            "Monthly and cumulative values are separate.",
            "National and regional totals are preserved.",
            "DVC is classified as a utility/entity.",
            "Jammu and Kashmir and Ladakh are retained as a combined group.",
            "State and regional totals must not be added together.",
            "Unaligned rows are flagged for review.",
            "A single reporting month is not a historical time series."
        ]
    }

    # --------------------------------------------------------
    # 15. STAGE ALL OUTPUTS BEFORE REPLACING EXISTING FILES
    # --------------------------------------------------------

    staged_files = {}
    destinations = {}

    try:

        for report_type, dataframe in dataframes.items():

            destination = (
                PROCESSED
                / f"cea_{report_type}_{report_month}.csv"
            )

            staged_files[report_type] = stage_csv(
                dataframe,
                destination
            )

            destinations[report_type] = destination

        staged_files["combined"] = stage_csv(
            combined,
            combined_file
        )

        destinations["combined"] = combined_file

        staged_files["quality"] = stage_json(
            quality_report,
            quality_file
        )

        destinations["quality"] = quality_file

        # All files have been successfully staged.
        # Now replace the corresponding outputs.
        for key in staged_files:

            os.replace(
                staged_files[key],
                destinations[key]
            )

    finally:

        # Remove any temporary files left behind.
        for temporary_path in staged_files.values():

            if temporary_path.exists():
                temporary_path.unlink()

    # --------------------------------------------------------
    # 16. FINAL SUMMARY
    # --------------------------------------------------------

    print("\n" + "=" * 65)
    print("COMBINED CEA DATASET")
    print("=" * 65)

    print(f"Reporting month: {report_month}")
    print(f"Combined records: {len(combined)}")

    print("\nGeography classification:")

    print(
        combined["geography_type"]
        .value_counts()
        .to_string()
    )

    print("\nMerge status:")

    print(
        combined["merge_status"]
        .value_counts()
        .to_string()
    )

    print("\nSample records:")

    print(
        combined[
            [
                "geography",
                "geography_type",
                "reporting_month",
                "merge_status"
            ]
        ].head(20).to_string(index=False)
    )

    print("\nSaved outputs:")

    for destination in destinations.values():
        print(destination)

    print("\nCEA report structuring completed successfully.")


# ============================================================
# 17. RUN
# ============================================================

if __name__ == "__main__":

    try:
        main()

    except (
        FileNotFoundError,
        ValueError,
        KeyError,
        OSError,
        RuntimeError,
        json.JSONDecodeError
    ) as error:

        print(f"\nPROCESSING ERROR: {error}")
