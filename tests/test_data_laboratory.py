import hashlib
import io
import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from frontend.data_laboratory import (
    export_table,
    extract_pdf_page,
    frequency_for_table,
    get_database_info,
    list_data_files,
    read_database_copy,
    read_preview_file,
    read_period_preview,
    read_table_preview,
    resolve_data_file,
    source_for_table,
    period_column_for_table,
    _complete_week_ranges,
    _period_values,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "data" / "processed" / "gridpulse.duckdb"


def test_actual_database_schema_and_tables_are_readable():
    info = get_database_info(DATABASE_PATH)

    assert info.database_name
    assert info.current_schema in info.schemas
    assert info.duckdb_version.startswith("v")
    assert info.size_bytes == DATABASE_PATH.stat().st_size
    assert {table.name for table in info.tables} == {
        "cea_energy",
        "cea_peak",
        "cea_power_supply",
        "npp_daily_fuel_generation",
        "npp_daily_generation_aggregates",
        "npp_daily_generation_stations",
        "npp_daily_generation_units",
        "npp_generation",
    }
    assert all(table.row_count >= 0 and table.columns for table in info.tables)

    preview = read_table_preview(DATABASE_PATH, "main", "cea_energy", limit=3)
    assert len(preview) == 3
    assert {"geography", "reporting_month"} <= set(preview.columns)


@pytest.mark.parametrize("export_format", ["CSV", "Excel", "JSON", "Parquet"])
def test_actual_table_exports_round_trip_without_changing_database(
    tmp_path, export_format
):
    original_digest = hashlib.sha256(DATABASE_PATH.read_bytes()).digest()
    actual_row_count = next(
        table.row_count
        for table in get_database_info(DATABASE_PATH).tables
        if table.schema == "main" and table.name == "cea_energy"
    )
    payload, filename, _ = export_table(
        DATABASE_PATH, "main", "cea_energy", export_format
    )
    assert filename.endswith(
        {"CSV": ".csv", "Excel": ".xlsx", "JSON": ".json", "Parquet": ".parquet"}[
            export_format
        ]
    )

    if export_format == "CSV":
        exported = pd.read_csv(io.BytesIO(payload))
        assert len(exported) == actual_row_count
    elif export_format == "Excel":
        exported = pd.read_excel(io.BytesIO(payload))
        assert len(exported) == actual_row_count
    elif export_format == "JSON":
        exported = json.loads(payload)
        assert len(exported) == actual_row_count
    else:
        parquet_path = tmp_path / filename
        parquet_path.write_bytes(payload)
        with duckdb.connect(":memory:") as connection:
            row_count = connection.execute(
                "SELECT COUNT(*) FROM read_parquet(?)", [str(parquet_path)]
            ).fetchone()[0]
        assert row_count == actual_row_count

    assert hashlib.sha256(DATABASE_PATH.read_bytes()).digest() == original_digest


def test_actual_raw_and_processed_files_are_previewable_read_only():
    raw_directory = PROJECT_ROOT / "data" / "raw"
    processed_directory = PROJECT_ROOT / "data" / "processed"
    raw_files = list_data_files(raw_directory)
    processed_files = list_data_files(processed_directory)
    assert raw_files
    assert processed_files

    excel_file = next(item for item in raw_files if item.extension == ".xls")
    excel_path = resolve_data_file(raw_directory, excel_file.relative_path)
    size_before = excel_path.stat().st_size
    excel_preview = read_preview_file(excel_path, row_limit=20)
    assert not excel_preview.empty
    assert excel_path.stat().st_size == size_before

    pdf_file = next(item for item in raw_files if item.extension == ".pdf")
    page_count, _ = extract_pdf_page(
        resolve_data_file(raw_directory, pdf_file.relative_path), 1
    )
    assert page_count >= 1

    csv_file = next(item for item in processed_files if item.extension == ".csv")
    processed_preview = read_preview_file(
        resolve_data_file(processed_directory, csv_file.relative_path),
        row_limit=20,
    )
    assert not processed_preview.empty


def test_complete_database_download_is_an_exact_read_only_copy():
    original = DATABASE_PATH.read_bytes()
    assert read_database_copy(DATABASE_PATH) == original


def test_source_frequency_and_periods_are_derived_from_actual_tables():
    info = get_database_info(DATABASE_PATH)
    tables = {table.name: table for table in info.tables}

    assert source_for_table("cea_energy") == "CEA"
    assert source_for_table("npp_generation") == "NPP"
    assert frequency_for_table(tables["cea_energy"]) == "Monthly"
    assert frequency_for_table(tables["npp_daily_fuel_generation"]) == "Daily"
    assert period_column_for_table(tables["npp_generation"]) == "reporting_period"
    assert _period_values(DATABASE_PATH, tables["cea_energy"], "Monthly") == {
        "2026-10": "2026-10"
    }
    assert _period_values(DATABASE_PATH, tables["npp_generation"], "Monthly") == {
        "2026-11": "NOV-2026"
    }
    assert _period_values(
        DATABASE_PATH, tables["npp_daily_fuel_generation"], "Daily"
    ) == {"2026-12-17": "2026-12-17"}
    assert _complete_week_ranges(
        DATABASE_PATH, [tables["npp_daily_generation_stations"]]
    ) == {}

    filtered = read_period_preview(
        DATABASE_PATH,
        "main",
        "npp_daily_fuel_generation",
        "reporting_date",
        limit=50,
        period_value="2026-12-17",
    )
    assert len(filtered) == 11
    assert set(filtered["reporting_date"]) == {"2026-12-17"}


def test_file_resolver_rejects_paths_outside_the_data_root(tmp_path):
    (tmp_path / "inside.csv").write_text("value\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="outside"):
        resolve_data_file(tmp_path, "..\\outside.csv")
