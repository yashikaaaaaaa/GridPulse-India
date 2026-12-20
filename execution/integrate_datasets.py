
import json
import os
import re
import tempfile
from pathlib import Path
from datetime import datetime, timezone

import duckdb
import pandas as pd


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
CATALOGUE_DIR = DATA_DIR / "catalogue"

DB_PATH = DATA_DIR / "gridpulse.duckdb"

CEA_QUALITY_PATH = CATALOGUE_DIR / "cea_parsing_quality.json"
NPP_DAILY_QUALITY_PATH = (
    CATALOGUE_DIR / "npp_daily_generation_quality.json"
)
NPP_MONTHLY_QUALITY_PATH = (
    CATALOGUE_DIR / "npp_monthly_generation_quality.json"
)

CEA_LOG_PATH = CATALOGUE_DIR / "ingestion_log.json"
NPP_LOG_PATH = CATALOGUE_DIR / "npp_ingestion_log.json"

INTEGRATED_CATALOGUE_PATH = (
    CATALOGUE_DIR / "integrated_catalogue.json"
)


# ============================================================
# 2. GENERAL HELPERS
# ============================================================

def load_json(path):

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_csv(path):

    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    dataframe = pd.read_csv(path)

    if dataframe.empty:
        raise ValueError(f"CSV contains no records: {path}")

    return dataframe


def require_columns(dataframe, columns, dataset_name):

    missing = [
        column for column in columns
        if column not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            f"{dataset_name} is missing columns: {missing}"
        )


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalise_filename(value):

    return (
        str(value)
        .replace("\\", "/")
        .split("/")[-1]
        .lower()
    )


def parse_month(value):

    match = re.fullmatch(
        r"(\d{4})-(\d{2})",
        str(value).strip()
    )

    if not match:
        raise ValueError(
            f"Invalid reporting month: {value}"
        )

    year = int(match.group(1))
    month = int(match.group(2))

    if not 1 <= month <= 12:
        raise ValueError(
            f"Invalid reporting month: {value}"
        )

    return f"{year:04d}-{month:02d}"


def parse_npp_month(value):

    match = re.fullmatch(
        r"([A-Za-z]{3})-(\d{4})",
        str(value).strip()
    )

    if not match:
        raise ValueError(
            f"Invalid NPP reporting period: {value}"
        )

    try:
        parsed = datetime.strptime(
            f"{match.group(1).title()}-{match.group(2)}",
            "%b-%Y"
        )
    except ValueError as error:
        raise ValueError(
            f"Could not interpret NPP reporting period: {value}"
        ) from error

    return parsed.strftime("%Y-%m")


def parse_daily_date(value):

    value = str(value).strip()

    formats = [
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y/%m/%d"
    ]

    for date_format in formats:

        try:
            return datetime.strptime(
                value,
                date_format
            ).date().isoformat()

        except ValueError:
            continue

    raise ValueError(
        f"Unsupported reporting date format: {value}"
    )


def find_log_entry(
    entries,
    filename=None,
    dataset_id=None
):

    matches = []

    for entry in entries:

        if (
            dataset_id
            and entry.get("dataset_id") != dataset_id
        ):
            continue

        if filename:

            logged_filename = entry.get("local_file", "")

            if (
                normalise_filename(logged_filename)
                != normalise_filename(filename)
            ):
                continue

        matches.append(entry)

    if not matches:
        raise ValueError(
            "No matching ingestion entry found: "
            f"dataset_id={dataset_id}, filename={filename}"
        )

    return max(
        matches,
        key=lambda item: item.get("retrieved_at_utc", "")
    )


def stage_json(data, destination):

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".json",
            prefix="integrated_catalogue_",
            dir=destination.parent,
            delete=False
        ) as file:

            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False
            )

            file.write("\n")
            temporary_path = Path(file.name)

        return temporary_path

    except Exception:

        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

        raise


# ============================================================
# 3. QUALITY REPORT VALIDATION
# ============================================================

def validate_quality_reports():

    cea_quality = load_json(CEA_QUALITY_PATH)

    daily_quality = load_json(
        NPP_DAILY_QUALITY_PATH
    )

    monthly_quality = load_json(
        NPP_MONTHLY_QUALITY_PATH
    )

    if cea_quality.get("processing_status") != "passed":
        raise ValueError(
            "CEA parsing quality validation failed."
        )

    if (
        daily_quality.get("validation", {}).get("status")
        != "passed"
    ):
        raise ValueError(
            "NPP daily generation quality validation failed."
        )

    if (
        monthly_quality.get("validation", {}).get("status")
        != "passed"
    ):
        raise ValueError(
            "NPP monthly generation quality validation failed."
        )

    print("CEA quality report: PASSED")
    print("NPP daily quality report: PASSED")
    print("NPP monthly quality report: PASSED")

    return (
        cea_quality,
        daily_quality,
        monthly_quality
    )


# ============================================================
# 4. LOAD CEA DATASET
# ============================================================

def load_cea_data(quality):

    reporting_month = parse_month(
        quality.get("reporting_month")
    )

    csv_path = (
        PROCESSED_DIR
        / f"cea_combined_{reporting_month}.csv"
    )

    dataframe = load_csv(csv_path)

    require_columns(
        dataframe,
        [
            "geography",
            "geography_type",
            "reporting_month"
        ],
        "CEA combined dataset"
    )

    months = (
        dataframe["reporting_month"]
        .dropna()
        .astype(str)
        .unique()
    )

    if (
        len(months) != 1
        or parse_month(months[0]) != reporting_month
    ):
        raise ValueError(
            "CEA CSV reporting month does not match "
            "the quality report."
        )

    if dataframe["geography"].isna().any():
        raise ValueError(
            "CEA contains missing geography values."
        )

    if dataframe.duplicated(
        subset=["geography", "reporting_month"]
    ).any():
        raise ValueError(
            "CEA contains duplicate geography/month records."
        )

    print(
        f"CEA loaded: {len(dataframe)} records | "
        f"Reporting month: {reporting_month}"
    )

    return dataframe, reporting_month


# ============================================================
# 5. LOAD NPP DAILY GENERATION
# ============================================================

def load_daily_generation(quality):

    reporting_date = parse_daily_date(
        quality.get("reporting_date")
    )

    stations = load_csv(
        PROCESSED_DIR / "npp_daily_generation_stations.csv"
    )

    units = load_csv(
        PROCESSED_DIR / "npp_daily_generation_units.csv"
    )

    aggregates = load_csv(
        PROCESSED_DIR / "npp_daily_generation_aggregates.csv"
    )

    datasets = {
        "stations": stations,
        "units": units,
        "aggregates": aggregates
    }

    for name, dataframe in datasets.items():

        require_columns(
            dataframe,
            ["reporting_date"],
            f"NPP daily {name}"
        )

        dates = (
            dataframe["reporting_date"]
            .dropna()
            .map(parse_daily_date)
            .unique()
        )

        if len(dates) != 1 or dates[0] != reporting_date:
            raise ValueError(
                f"NPP daily {name} reporting date "
                "does not match its quality report."
            )

    print(
        f"NPP daily generation loaded: "
        f"{len(stations)} stations, "
        f"{len(units)} units, "
        f"{len(aggregates)} aggregates | "
        f"Date: {reporting_date}"
    )

    return (
        stations,
        units,
        aggregates,
        reporting_date
    )


# ============================================================
# 6. LOAD NPP DAILY FUEL GENERATION
# ============================================================

def load_daily_fuel():

    fuel = load_csv(
        PROCESSED_DIR / "npp_daily_fuel_generation.csv"
    )

    require_columns(
        fuel,
        [
            "record_type",
            "today_actual_mu",
            "current_month_actual_mu",
            "fy_actual_mu"
        ],
        "NPP daily fuel dataset"
    )

    measurement_columns = [
        "today_actual_mu",
        "current_month_actual_mu",
        "fy_actual_mu"
    ]

    for column in measurement_columns:

        fuel[column] = pd.to_numeric(
            fuel[column],
            errors="coerce"
        )

    if fuel[measurement_columns].isna().any().any():
        raise ValueError(
            "Daily fuel dataset contains missing or invalid "
            "generation measurements."
        )

    if (fuel[measurement_columns] < 0).any().any():
        raise ValueError(
            "Daily fuel dataset contains negative measurements."
        )

    print(
        f"NPP daily fuel loaded: {len(fuel)} records"
    )

    return fuel


# ============================================================
# 7. LOAD NPP MONTHLY GENERATION
# ============================================================

def load_monthly_generation(quality):

    reporting_period = parse_month(
        quality.get("reporting_period")
    )

    monthly = load_csv(
        PROCESSED_DIR / "npp_monthly_generation_all.csv"
    )

    require_columns(
        monthly,
        [
            "reporting_period",
            "record_name",
            "record_type"
        ],
        "NPP monthly generation"
    )

    periods = (
        monthly["reporting_period"]
        .dropna()
        .astype(str)
        .unique()
    )

    if (
        len(periods) != 1
        or parse_month(periods[0]) != reporting_period
    ):
        raise ValueError(
            "NPP monthly CSV reporting period does not "
            "match the quality report."
        )

    if monthly["record_name"].isna().any():
        raise ValueError(
            "NPP monthly generation contains missing record names."
        )

    print(
        f"NPP monthly generation loaded: "
        f"{len(monthly)} records | "
        f"Period: {reporting_period}"
    )

    return monthly, reporting_period


# ============================================================
# 8. VALIDATE SOURCE PROVENANCE
# ============================================================

def validate_provenance(
    cea_quality,
    daily_quality,
    monthly_quality,
    daily_date
):

    cea_log = load_json(CEA_LOG_PATH)
    npp_log = load_json(NPP_LOG_PATH)

    if not isinstance(cea_log, list):
        raise ValueError(
            "CEA ingestion log must be a JSON list."
        )

    if not isinstance(npp_log, list):
        raise ValueError(
            "NPP ingestion log must be a JSON list."
        )

    # CEA energy and peak source records.

    energy_entry = find_log_entry(
        cea_log,
        dataset_id="cea_power_supply_energy"
    )

    peak_entry = find_log_entry(
        cea_log,
        dataset_id="cea_power_supply_peak"
    )

    expected_cea_month = parse_month(
        cea_quality["reporting_month"]
    )

    for label, entry in [
        ("CEA energy", energy_entry),
        ("CEA peak", peak_entry)
    ]:

        source_month = entry.get("reporting_month")

        if not source_month:
            raise ValueError(
                f"{label} ingestion entry has no reporting_month."
            )

        if parse_month(source_month) != expected_cea_month:
            raise ValueError(
                f"{label} reporting month does not match "
                "the CEA quality report."
            )

    # NPP daily generation source.

    daily_entry = find_log_entry(
        npp_log,
        filename=daily_quality["source_file"],
        dataset_id="daily_generation_detail"
    )

    if parse_daily_date(
        daily_entry.get("reporting_date")
    ) != daily_date:
        raise ValueError(
            "NPP daily generation log date does not match "
            "the processed dataset."
        )

    # NPP monthly generation source.

    monthly_entry = find_log_entry(
        npp_log,
        filename=monthly_quality["source_file"],
        dataset_id="monthly_actual_detail"
    )

    expected_monthly_period = parse_month(
        monthly_quality["reporting_period"]
    )

    logged_month = parse_npp_month(
        monthly_entry.get("reporting_date")
    )

    if logged_month != expected_monthly_period:
        raise ValueError(
            "NPP monthly source reporting period does not "
            "match the quality report."
        )

    # NPP daily fuel source.

    fuel_entry = find_log_entry(
        npp_log,
        dataset_id="daily_fuel_generation"
    )

    if parse_daily_date(
        fuel_entry.get("reporting_date")
    ) != daily_date:
        raise ValueError(
            "NPP daily fuel source date does not match "
            "the daily generation reporting date."
        )

    provenance = {
        "cea_energy": energy_entry,
        "cea_peak": peak_entry,
        "npp_daily_generation": daily_entry,
        "npp_daily_fuel": fuel_entry,
        "npp_monthly_generation": monthly_entry
    }

    print("CEA energy provenance: VALIDATED")
    print("CEA peak provenance: VALIDATED")
    print("NPP daily generation provenance: VALIDATED")
    print("NPP daily fuel provenance: VALIDATED")
    print("NPP monthly generation provenance: VALIDATED")

    return provenance


# ============================================================
# 9. CREATE INTEGRATED CATALOGUE
# ============================================================

def create_integrated_catalogue(
    cea,
    cea_month,
    stations,
    units,
    aggregates,
    daily_date,
    fuel,
    monthly,
    monthly_period,
    provenance
):

    catalogue = {

        "project": "GridPulse India",

        "catalogue_version": "1.0",

        "updated_at_utc": utc_now(),

        "data_sources": {

            "CEA": {

                "source_type": "published_monthly_reports",

                "reporting_month": cea_month,

                "record_count": len(cea),

                "energy_source": provenance["cea_energy"],

                "peak_source": provenance["cea_peak"]
            },

            "NPP": {

                "daily_generation": {

                    "reporting_date": daily_date,

                    "station_records": len(stations),

                    "unit_records": len(units),

                    "aggregate_records": len(aggregates),

                    "source": provenance[
                        "npp_daily_generation"
                    ]
                },

                "daily_fuel_generation": {

                    "record_count": len(fuel),

                    "source": provenance[
                        "npp_daily_fuel"
                    ]
                },

                "monthly_generation": {

                    "reporting_period": monthly_period,

                    "record_count": len(monthly),

                    "source": provenance[
                        "npp_monthly_generation"
                    ]
                }
            }
        },

        "database": {

            "file": str(
                DB_PATH.relative_to(ROOT)
            ),

            "tables": [
                "cea_combined",
                "npp_daily_stations",
                "npp_daily_units",
                "npp_daily_aggregates",
                "npp_daily_fuel",
                "npp_monthly_generation"
            ],

            "views": [
                "cea_npp_monthly_overview"
            ]
        },

        "data_disclaimer": (
            "GridPulse India uses published CEA and NPP reports. "
            "The latest published reporting period is not equivalent "
            "to live grid telemetry."
        )
    }

    return catalogue


# ============================================================
# 10. DATABASE RESULT HELPER
# ============================================================

def execute_fetchall(connection, query):

    """
    Execute a query and fully consume its result.

    This prevents unfinished DuckDB results from blocking
    subsequent operations on the same connection.
    """

    result = connection.execute(query)

    rows = result.fetchall()

    return rows


# ============================================================
# 11. REFRESH DUCKDB
# ============================================================

def refresh_database(
    cea,
    stations,
    units,
    aggregates,
    fuel,
    monthly
):

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = duckdb.connect(
        str(DB_PATH)
    )

    transaction_started = False

    try:

        execute_fetchall(
            connection,
            "BEGIN TRANSACTION"
        )

        transaction_started = True

        datasets = {

            "cea_combined": cea,

            "npp_daily_stations": stations,

            "npp_daily_units": units,

            "npp_daily_aggregates": aggregates,

            "npp_daily_fuel": fuel,

            "npp_monthly_generation": monthly
        }

        for table_name, dataframe in datasets.items():

            print(
                f"\nRefreshing table: {table_name}"
            )

            connection.register(
                "integration_dataframe",
                dataframe
            )

            try:

                execute_fetchall(
                    connection,
                    f"""
                    CREATE OR REPLACE TABLE {table_name}
                    AS
                    SELECT *
                    FROM integration_dataframe
                    """
                )

                count_result = execute_fetchall(
                    connection,
                    f"SELECT COUNT(*) FROM {table_name}"
                )

                database_count = count_result[0][0]

                if database_count != len(dataframe):

                    raise ValueError(
                        f"Record count mismatch in {table_name}. "
                        f"Expected {len(dataframe)}, "
                        f"received {database_count}."
                    )

                print(
                    f"Table refreshed: {table_name} "
                    f"({database_count} records)"
                )

            finally:

                # The CREATE and COUNT query results have both
                # been fully consumed before unregistering.

                connection.unregister(
                    "integration_dataframe"
                )

        # Create monthly overview view.

        execute_fetchall(
            connection,
            """
            CREATE OR REPLACE VIEW cea_npp_monthly_overview AS

            SELECT
                c.geography,
                c.geography_type,
                c.reporting_month,
                n.reporting_period,
                n.record_name,
                n.record_type

            FROM cea_combined c

            INNER JOIN npp_monthly_generation n

                ON c.reporting_month = n.reporting_period
            """
        )

        view_result = execute_fetchall(
            connection,
            """
            SELECT COUNT(*)
            FROM cea_npp_monthly_overview
            """
        )

        print(
            f"\nMonthly overview view created: "
            f"{view_result[0][0]} rows"
        )

        # Commit only after all tables and view are verified.

        execute_fetchall(
            connection,
            "COMMIT"
        )

        transaction_started = False

        print(
            "\nDuckDB transaction committed successfully."
        )

    except Exception:

        if transaction_started:

            execute_fetchall(
                connection,
                "ROLLBACK"
            )

            transaction_started = False

            print(
                "Database transaction rolled back."
            )

        raise

    finally:

        connection.close()


# ============================================================
# 12. MAIN INTEGRATION PIPELINE
# ============================================================

def main():

    print("=" * 65)
    print("GRIDPULSE INDIA - DATASET INTEGRATION")
    print("=" * 65)

    temporary_catalogue = None

    try:

        # STEP 1: Validate quality reports.

        print(
            "\nSTEP 1: Validating quality reports"
        )

        (
            cea_quality,
            daily_quality,
            monthly_quality
        ) = validate_quality_reports()

        # STEP 2: Load CEA.

        print(
            "\nSTEP 2: Loading CEA dataset"
        )

        cea, cea_month = load_cea_data(
            cea_quality
        )

        # STEP 3: Load NPP daily generation.

        print(
            "\nSTEP 3: Loading NPP daily generation"
        )

        (
            stations,
            units,
            aggregates,
            daily_date
        ) = load_daily_generation(
            daily_quality
        )

        # STEP 4: Load NPP daily fuel.

        print(
            "\nSTEP 4: Loading NPP daily fuel"
        )

        fuel = load_daily_fuel()

        # STEP 5: Load NPP monthly generation.

        print(
            "\nSTEP 5: Loading NPP monthly generation"
        )

        monthly, monthly_period = load_monthly_generation(
            monthly_quality
        )

        # STEP 6: Validate provenance.

        print(
            "\nSTEP 6: Validating source provenance"
        )

        provenance = validate_provenance(
            cea_quality,
            daily_quality,
            monthly_quality,
            daily_date
        )

        # STEP 7: Prepare integrated catalogue.

        print(
            "\nSTEP 7: Preparing integrated catalogue"
        )

        catalogue = create_integrated_catalogue(
            cea,
            cea_month,
            stations,
            units,
            aggregates,
            daily_date,
            fuel,
            monthly,
            monthly_period,
            provenance
        )

        # Stage catalogue before modifying the database.

        temporary_catalogue = stage_json(
            catalogue,
            INTEGRATED_CATALOGUE_PATH
        )

        # STEP 8: Refresh database.

        print(
            "\nSTEP 8: Refreshing DuckDB"
        )

        refresh_database(
            cea,
            stations,
            units,
            aggregates,
            fuel,
            monthly
        )

        # STEP 9: Publish catalogue.

        print(
            "\nSTEP 9: Publishing integrated catalogue"
        )

        os.replace(
            temporary_catalogue,
            INTEGRATED_CATALOGUE_PATH
        )

        temporary_catalogue = None

        print("\n" + "=" * 65)
        print(
            "GRIDPULSE DATASET INTEGRATION COMPLETED"
        )
        print("=" * 65)

        print(
            f"CEA reporting month: {cea_month}"
        )

        print(
            f"NPP daily reporting date: {daily_date}"
        )

        print(
            f"NPP monthly reporting period: {monthly_period}"
        )

        print(
            f"Database: {DB_PATH}"
        )

        print(
            f"Catalogue: {INTEGRATED_CATALOGUE_PATH}"
        )

    except Exception as error:

        print("\n" + "=" * 65)
        print(
            "DATASET INTEGRATION FAILED"
        )
        print("=" * 65)

        print(
            f"Reason: {error}"
        )

        raise

    finally:

        if (
            temporary_catalogue is not None
            and temporary_catalogue.exists()
        ):

            temporary_catalogue.unlink()


# ============================================================
# 13. EXECUTION
# ============================================================

if __name__ == "__main__":
    main()
