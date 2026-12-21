
from pathlib import Path
import sys
import math
from datetime import date, datetime

import numpy as np
import duckdb
from fastmcp import FastMCP


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ==================================================
# 2. IMPORT GRIDPULSE MODULES
# ==================================================

from execution.query_engine import (
    GridPulseQueryEngine,
    DATABASE_PATH
)

from discovery.knn_discovery import verify_database


# ==================================================
# 3. INITIALIZE MCP SERVER
# ==================================================

mcp = FastMCP(name="GridPulse India MCP Server")

engine = GridPulseQueryEngine()


# ==================================================
# 4. INPUT VALIDATION
# ==================================================

def validate_limit(limit):

    if not isinstance(limit, int) or isinstance(limit, bool):
        raise ValueError("Limit must be an integer.")

    if not 1 <= limit <= 50:
        raise ValueError("Limit must be between 1 and 50.")

    return limit


def validate_dataset_id(dataset_id):

    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise ValueError("Dataset ID must be a non-empty string.")

    return dataset_id.strip()


# ==================================================
# 5. JSON DATA CLEANING
# ==================================================

def clean_for_json(value):
    """
    Convert NumPy values, dates and non-finite numbers
    into JSON-compatible Python values.
    """

    if isinstance(value, dict):
        return {
            key: clean_for_json(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            clean_for_json(item)
            for item in value
        ]

    if isinstance(value, np.generic):
        return clean_for_json(value.item())

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, float) and not math.isfinite(value):
        return None

    return value


# ==================================================
# 6. READ-ONLY DATABASE HELPERS
# ==================================================

DAILY_TABLES = {
    "npp_daily_generation_stations",
    "npp_daily_generation_units",
    "npp_daily_fuel_generation"
}


def run_daily_query(sql, parameters):
    """
    Execute a predefined SQL query against the
    integrated GridPulse database.
    """

    connection = duckdb.connect(
        str(DATABASE_PATH),
        read_only=True
    )

    try:
        dataframe = connection.execute(
            sql,
            parameters
        ).fetchdf()

        return clean_for_json(
            dataframe.to_dict(orient="records")
        )

    finally:
        connection.close()


def get_table_provenance(table):
    """
    Retrieve the source details for an approved table.

    Table names are checked against an allowlist.
    """

    allowed_tables = {
        "cea_energy",
        "cea_peak",
        "npp_generation",
        "npp_daily_generation_stations",
        "npp_daily_generation_units",
        "npp_daily_fuel_generation"
    }

    if table not in allowed_tables:
        raise ValueError("Invalid source table.")

    connection = duckdb.connect(
        str(DATABASE_PATH),
        read_only=True
    )

    try:
        sql = f"""
            SELECT DISTINCT
                source_download_url,
                CAST(retrieved_at_utc AS VARCHAR),
                source_sha256,
                source_publisher
            FROM {table}
            LIMIT 1
        """

        result = connection.execute(sql).fetchone()

        if result is None:
            return {}

        return clean_for_json({
            "source_download_url": result[0],
            "retrieved_at_utc": result[1],
            "source_sha256": result[2],
            "source_publisher": result[3]
        })

    finally:
        connection.close()


# ==================================================
# 7. TOOL 1 - DATASET DISCOVERY
# ==================================================

@mcp.tool
def discover_datasets(question: str, top_k: int = 3) -> dict:
    """
    Discover relevant electricity datasets using
    the TF-IDF and KNN discovery engine.
    """

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be a non-empty string.")

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or not 1 <= top_k <= 3
    ):
        raise ValueError("top_k must be between 1 and 3.")

    results = engine.discover_dataset(question)
    results = results[:top_k]
    results = verify_database(results)

    return clean_for_json({
        "question": question,
        "message": "Dataset discovery completed.",
        "datasets": results
    })


# ==================================================
# 8. TOOL 2 - ENERGY SHORTAGE
# ==================================================

@mcp.tool
def query_energy_shortage(limit: int = 10) -> dict:
    """
    Retrieve state-wise electricity energy shortages
    from the official CEA energy report.
    """

    limit = validate_limit(limit)

    return clean_for_json(
        engine.execute_query(
            "Which states have the highest electricity shortages?",
            limit=limit
        )
    )


# ==================================================
# 9. TOOL 3 - PEAK POWER DEMAND
# ==================================================

@mcp.tool
def query_peak_demand(limit: int = 10) -> dict:
    """
    Retrieve state-wise peak electricity demand and
    unmet peak demand from the CEA report.
    """

    limit = validate_limit(limit)

    return clean_for_json(
        engine.execute_query(
            "Compare peak power demand across states.",
            limit=limit
        )
    )


# ==================================================
# 10. TOOL 4 - MONTHLY FUEL GENERATION
# ==================================================

@mcp.tool
def query_generation_by_fuel(limit: int = 10) -> dict:
    """
    Retrieve monthly and cumulative generation grouped
    by fuel category from NPP monthly summary records.

    Results require hierarchy and coverage validation
    before being interpreted as all-India totals.
    """

    limit = validate_limit(limit)

    return clean_for_json(
        engine.execute_query(
            "Show electricity generation by fuel type.",
            limit=limit
        )
    )


# ==================================================
# 11. TOOL 5 - TOP GENERATING POWER STATIONS
# ==================================================

@mcp.tool
def query_top_power_stations(limit: int = 10) -> dict:
    """
    Retrieve monthly generation records classified
    as provisional plant candidates in NPP.
    """

    limit = validate_limit(limit)

    return clean_for_json(
        engine.execute_query(
            "Which power plants generate the most electricity?",
            limit=limit
        )
    )


# ==================================================
# 12. TOOL 6 - SOURCE PROVENANCE
# ==================================================

@mcp.tool
def get_source_provenance(dataset_id: str) -> dict:
    """
    Retrieve source URL, retrieval timestamp and
    SHA-256 checksum for a registered dataset.
    """

    dataset_id = validate_dataset_id(dataset_id)

    dataset_tables = {
        "cea_power_supply_energy": "cea_energy",
        "cea_power_supply_peak": "cea_peak",
        "npp_monthly_generation_actual": "npp_generation",
        "npp_daily_generation_stations": "npp_daily_generation_stations",
        "npp_daily_generation_units": "npp_daily_generation_units",
        "npp_daily_fuel_generation": "npp_daily_fuel_generation"
    }

    table = dataset_tables.get(dataset_id)

    if table is None:
        raise ValueError(
            "Unknown dataset ID. Provide a registered GridPulse dataset."
        )

    return clean_for_json({
        "dataset_id": dataset_id,
        "table": table,
        "provenance": get_table_provenance(table)
    })


# ==================================================
# 13. TOOL 7 - DAILY STATION GENERATION
# ==================================================

@mcp.tool
def query_daily_station_generation(limit: int = 10) -> dict:
    """
    Retrieve station-level daily electricity generation
    from the NPP DGR2 report.

    These are provisional station candidates extracted
    from the official report hierarchy.
    """

    limit = validate_limit(limit)

    sql = """
        SELECT
            reporting_date,
            region,
            state,
            sector,
            generation_type,
            station_name,
            monitored_capacity_mw,
            today_program_mu,
            today_actual_mu,
            fy_program_mu,
            fy_actual_mu,
            coal_stock_days,
            capacity_under_outage_mw,
            source_excel_row
        FROM npp_daily_generation_stations
        WHERE reporting_date = (
            SELECT MAX(reporting_date)
            FROM npp_daily_generation_stations
        )
          AND today_actual_mu IS NOT NULL
        ORDER BY today_actual_mu DESC
        LIMIT ?
    """

    records = run_daily_query(sql, [limit])

    return clean_for_json({
        "success": True,
        "dataset": "NPP Daily Generation Detail",
        "table": "npp_daily_generation_stations",
        "reporting_date": records[0]["reporting_date"] if records else None,
        "records_found": len(records),
        "interpretation_note": (
            "Station candidates are provisional classifications. "
            "Do not add station and unit generation together."
        ),
        "results": records,
        "source": get_table_provenance(
            "npp_daily_generation_stations"
        )
    })


# ==================================================
# 14. TOOL 8 - DAILY UNIT STATUS AND OUTAGES
# ==================================================

@mcp.tool
def query_daily_unit_status(limit: int = 10) -> dict:
    """
    Retrieve unit-level daily generation, capacity,
    status indicators and outage information.
    """

    limit = validate_limit(limit)

    sql = """
        SELECT
            reporting_date,
            region,
            state,
            sector,
            generation_type,
            station_name,
            unit_number,
            unit_status_indicator,
            monitored_capacity_mw,
            today_program_mu,
            today_actual_mu,
            capacity_under_outage_mw,
            outage_date,
            expected_sync_date,
            remarks
        FROM npp_daily_generation_units
        WHERE reporting_date = (
            SELECT MAX(reporting_date)
            FROM npp_daily_generation_units
        )
        ORDER BY
            capacity_under_outage_mw DESC NULLS LAST,
            station_name,
            unit_number
        LIMIT ?
    """

    records = run_daily_query(sql, [limit])

    return clean_for_json({
        "success": True,
        "dataset": "NPP Daily Generation Unit Detail",
        "table": "npp_daily_generation_units",
        "reporting_date": records[0]["reporting_date"] if records else None,
        "records_found": len(records),
        "interpretation_note": (
            "These are unit-level records. "
            "Outage capacity is not the same as generation loss."
        ),
        "results": records,
        "source": get_table_provenance(
            "npp_daily_generation_units"
        )
    })


# ==================================================
# 15. TOOL 9 - DAILY FUEL GENERATION
# ==================================================

@mcp.tool
def query_daily_fuel_generation(limit: int = 10) -> dict:
    """
    Retrieve daily fuel-wise generation from the
    NPP DGR17 report.

    Includes fuel categories, thermal subtotal,
    Bhutan import and national total as separate records.
    """

    limit = validate_limit(limit)

    sql = """
        SELECT
            reporting_date,
            fuel_group,
            fuel_category,
            record_type,
            monitored_capacity_mw,
            today_program_mu,
            today_actual_mu,
            current_month_program_mu,
            current_month_actual_mu,
            fy_program_mu,
            fy_actual_mu
        FROM npp_daily_fuel_generation
        WHERE reporting_date = (
            SELECT MAX(reporting_date)
            FROM npp_daily_fuel_generation
        )
        ORDER BY
            CASE record_type
                WHEN 'national_total' THEN 0
                WHEN 'category_subtotal' THEN 1
                WHEN 'fuel_category' THEN 2
                WHEN 'import_category' THEN 3
                ELSE 4
            END,
            fuel_category
        LIMIT ?
    """

    records = run_daily_query(sql, [limit])

    return clean_for_json({
        "success": True,
        "dataset": "NPP Daily Fuel Generation",
        "table": "npp_daily_fuel_generation",
        "reporting_date": records[0]["reporting_date"] if records else None,
        "records_found": len(records),
        "interpretation_note": (
            "Do not add the thermal subtotal to its fuel categories, "
            "or the national total to the other records. "
            "The national total includes Bhutan imports."
        ),
        "results": records,
        "source": get_table_provenance(
            "npp_daily_fuel_generation"
        )
    })


# ==================================================
# 16. START MCP SERVER
# ==================================================

if __name__ == "__main__":

    print("Starting GridPulse India MCP Server...")
    print("Registered tools: 9")

    mcp.run()
