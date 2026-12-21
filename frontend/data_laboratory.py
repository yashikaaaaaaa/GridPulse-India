from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError
import xlrd


PREVIEW_ROW_LIMIT = 500
EXPORT_FORMATS = ("CSV", "Excel", "JSON", "Parquet")
DATA_SOURCES = ("CEA", "NPP", "Vidyut PRAVAH", "All Sources")
REPORTING_FREQUENCIES = ("Daily", "Weekly", "Monthly", "Yearly")
FORMAT_DETAILS = {
    "CSV": ("csv", "text/csv"),
    "Excel": (
        "xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    "JSON": ("json", "application/json"),
    "Parquet": ("parquet", "application/vnd.apache.parquet"),
}
EXCLUDED_SCHEMAS = ("information_schema", "pg_catalog")


@dataclass(frozen=True)
class DataFile:
    relative_path: str
    extension: str
    size_bytes: int
    modified_at: str


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    data_type: str
    nullable: bool
    ordinal_position: int


@dataclass(frozen=True)
class TableInfo:
    schema: str
    name: str
    table_type: str
    row_count: int
    columns: tuple[ColumnInfo, ...]


@dataclass(frozen=True)
class DatabaseInfo:
    database_name: str
    current_schema: str
    duckdb_version: str
    schemas: tuple[str, ...]
    tables: tuple[TableInfo, ...]
    size_bytes: int


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def list_data_files(directory: Path) -> list[DataFile]:
    if not directory.exists():
        return []

    files = []
    for path in directory.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        stat = path.stat()
        files.append(
            DataFile(
                relative_path=path.relative_to(directory).as_posix(),
                extension=path.suffix.lower(),
                size_bytes=stat.st_size,
                modified_at=datetime.fromtimestamp(stat.st_mtime)
                .astimezone()
                .isoformat(timespec="seconds"),
            )
        )
    return sorted(files, key=lambda item: item.relative_path.casefold())


def resolve_data_file(directory: Path, relative_path: str) -> Path:
    resolved_root = directory.resolve()
    resolved_path = (resolved_root / relative_path).resolve()
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("Selected file is outside the data directory.") from error
    if not resolved_path.is_file():
        raise FileNotFoundError(f"Data file not found: {relative_path}")
    return resolved_path


def get_database_info(database_path: Path) -> DatabaseInfo:
    if not database_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {database_path}")

    with duckdb.connect(str(database_path), read_only=True) as connection:
        database_name, current_schema, version = connection.execute(
            "SELECT current_database(), current_schema(), version()"
        ).fetchone()
        schemas = tuple(
            row[0]
            for row in connection.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name NOT IN (?, ?)
                ORDER BY schema_name
                """,
                EXCLUDED_SCHEMAS,
            ).fetchall()
        )
        table_rows = connection.execute(
            """
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema NOT IN (?, ?)
            ORDER BY table_schema, table_name
            """,
            EXCLUDED_SCHEMAS,
        ).fetchall()

        tables = []
        for schema, name, table_type in table_rows:
            qualified_name = (
                f"{quote_identifier(schema)}.{quote_identifier(name)}"
            )
            row_count = connection.execute(
                f"SELECT COUNT(*) FROM {qualified_name}"
            ).fetchone()[0]
            columns = tuple(
                ColumnInfo(
                    name=column_name,
                    data_type=data_type,
                    nullable=nullable == "YES",
                    ordinal_position=ordinal_position,
                )
                for (
                    column_name,
                    data_type,
                    nullable,
                    ordinal_position,
                ) in connection.execute(
                    """
                    SELECT column_name, data_type, is_nullable, ordinal_position
                    FROM information_schema.columns
                    WHERE table_schema = ? AND table_name = ?
                    ORDER BY ordinal_position
                    """,
                    [schema, name],
                ).fetchall()
            )
            tables.append(
                TableInfo(
                    schema=schema,
                    name=name,
                    table_type=table_type,
                    row_count=row_count,
                    columns=columns,
                )
            )

    return DatabaseInfo(
        database_name=database_name,
        current_schema=current_schema,
        duckdb_version=version,
        schemas=schemas,
        tables=tuple(tables),
        size_bytes=database_path.stat().st_size,
    )


def _validate_table(
    connection: duckdb.DuckDBPyConnection, schema: str, table_name: str
) -> None:
    exists = connection.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = ? AND table_name = ?
        """,
        [schema, table_name],
    ).fetchone()
    if exists is None:
        raise ValueError(f"Unknown DuckDB table: {schema}.{table_name}")


def read_table_preview(
    database_path: Path,
    schema: str,
    table_name: str,
    limit: int = 100,
) -> pd.DataFrame:
    if not 1 <= limit <= PREVIEW_ROW_LIMIT:
        raise ValueError(f"Preview limit must be between 1 and {PREVIEW_ROW_LIMIT}.")
    with duckdb.connect(str(database_path), read_only=True) as connection:
        _validate_table(connection, schema, table_name)
        qualified_name = (
            f"{quote_identifier(schema)}.{quote_identifier(table_name)}"
        )
        return connection.execute(
            f"SELECT * FROM {qualified_name} LIMIT ?", [limit]
        ).df()


def read_period_preview(
    database_path: Path,
    schema: str,
    table_name: str,
    period_column: str,
    limit: int,
    period_value: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    if not 1 <= limit <= PREVIEW_ROW_LIMIT:
        raise ValueError(f"Preview limit must be between 1 and {PREVIEW_ROW_LIMIT}.")
    qualified_table = (
        f"{quote_identifier(schema)}.{quote_identifier(table_name)}"
    )
    qualified_column = quote_identifier(period_column)
    if period_value is not None:
        predicate = f"CAST({qualified_column} AS VARCHAR) = ?"
        parameters = [period_value, limit]
    elif start_date is not None and end_date is not None:
        if end_date < start_date:
            raise ValueError("The period end date must not precede its start date.")
        predicate = f"TRY_CAST({qualified_column} AS DATE) BETWEEN ? AND ?"
        parameters = [start_date.isoformat(), end_date.isoformat(), limit]
    else:
        return read_table_preview(database_path, schema, table_name, limit)

    with duckdb.connect(str(database_path), read_only=True) as connection:
        _validate_table(connection, schema, table_name)
        column_exists = connection.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ? AND column_name = ?
            """,
            [schema, table_name, period_column],
        ).fetchone()
        if column_exists is None:
            raise ValueError(f"Unknown period column: {period_column}")
        return connection.execute(
            f"SELECT * FROM {qualified_table} WHERE {predicate} LIMIT ?",
            parameters,
        ).df()


def source_for_table(table_name: str) -> str:
    name = table_name.casefold()
    if name.startswith("cea_"):
        return "CEA"
    if name.startswith("npp_"):
        return "NPP"
    if "vidyut" in name or name.startswith("vp_"):
        return "Vidyut PRAVAH"
    return "Unknown"


def period_column_for_table(table: TableInfo) -> str | None:
    column_names = {column.name.casefold(): column.name for column in table.columns}
    for candidate in ("reporting_date", "reporting_month", "reporting_period", "reporting_year"):
        if candidate in column_names:
            return column_names[candidate]
    return None


def frequency_for_table(table: TableInfo) -> str | None:
    column_name = period_column_for_table(table)
    if column_name is None:
        return None
    normalized = column_name.casefold()
    if normalized.endswith("_date"):
        return "Daily"
    if normalized.endswith("_month") or normalized.endswith("_period"):
        return "Monthly"
    if normalized.endswith("_year"):
        return "Yearly"
    return None


def canonical_period(value: object, frequency: str) -> str | None:
    text = str(value).strip()
    if not text:
        return None
    if frequency == "Daily":
        try:
            return pd.to_datetime(text, errors="raise").date().isoformat()
        except (TypeError, ValueError):
            return None
    if frequency == "Monthly":
        for date_format in ("%Y-%m", "%b-%Y", "%B-%Y"):
            try:
                return datetime.strptime(text, date_format).strftime("%Y-%m")
            except ValueError:
                continue
        return None
    if frequency == "Yearly":
        try:
            year = int(text)
        except ValueError:
            return None
        return f"{year:04d}" if 1 <= year <= 9999 else None
    return None


def _period_values(
    database_path: Path, table: TableInfo, frequency: str
) -> dict[str, str]:
    period_column = period_column_for_table(table)
    if period_column is None or frequency_for_table(table) != frequency:
        return {}
    qualified_table = f"{quote_identifier(table.schema)}.{quote_identifier(table.name)}"
    qualified_column = quote_identifier(period_column)
    with duckdb.connect(str(database_path), read_only=True) as connection:
        rows = connection.execute(
            f"""
            SELECT DISTINCT CAST({qualified_column} AS VARCHAR)
            FROM {qualified_table}
            WHERE {qualified_column} IS NOT NULL
            ORDER BY 1
            """
        ).fetchall()
    periods = {}
    for (raw_value,) in rows:
        canonical = canonical_period(raw_value, frequency)
        if canonical is not None:
            periods[canonical] = raw_value
    return periods


def _complete_week_ranges(
    database_path: Path, tables: list[TableInfo]
) -> dict[str, tuple[date, date]]:
    complete_ranges = {}
    for table in tables:
        periods = _period_values(database_path, table, "Daily")
        observed_dates = {date.fromisoformat(value) for value in periods}
        if not observed_dates:
            continue
        current = min(observed_dates)
        last = max(observed_dates)
        current += timedelta(days=(-current.weekday()) % 7)
        while current + timedelta(days=6) <= last:
            week_end = current + timedelta(days=6)
            week = {current + timedelta(days=offset) for offset in range(7)}
            if week <= observed_dates:
                label = f"{current.isoformat()} — {week_end.isoformat()}"
                complete_ranges[label] = (current, week_end)
            current += timedelta(days=1)
    return dict(sorted(complete_ranges.items()))


def export_table(
    database_path: Path,
    schema: str,
    table_name: str,
    export_format: str,
) -> tuple[bytes, str, str]:
    if export_format not in FORMAT_DETAILS:
        raise ValueError(f"Unsupported export format: {export_format}")

    with duckdb.connect(str(database_path), read_only=True) as connection:
        _validate_table(connection, schema, table_name)
        qualified_name = (
            f"{quote_identifier(schema)}.{quote_identifier(table_name)}"
        )
        dataframe = connection.execute(
            f"SELECT * FROM {qualified_name}"
        ).df()

    extension, mime_type = FORMAT_DETAILS[export_format]
    if export_format == "CSV":
        payload = dataframe.to_csv(index=False).encode("utf-8")
    elif export_format == "Excel":
        output = tempfile.SpooledTemporaryFile()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            dataframe.to_excel(writer, index=False, sheet_name="data")
        output.seek(0)
        payload = output.read()
        output.close()
    elif export_format == "JSON":
        payload = dataframe.to_json(
            orient="records",
            force_ascii=False,
            indent=2,
            date_format="iso",
        ).encode("utf-8")
    else:
        with tempfile.TemporaryDirectory(prefix="gridpulse_export_") as folder:
            parquet_path = Path(folder) / f"{table_name}.parquet"
            with duckdb.connect(":memory:") as export_connection:
                export_connection.register("selected_table", dataframe)
                export_connection.execute(
                    "COPY selected_table TO "
                    f"{quote_literal(str(parquet_path))} (FORMAT PARQUET)"
                )
            payload = parquet_path.read_bytes()

    filename = f"{table_name}.{extension}"
    return payload, filename, mime_type


def read_database_copy(database_path: Path) -> bytes:
    if not database_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {database_path}")
    return database_path.read_bytes()


def read_preview_file(path: Path, row_limit: int = 200) -> pd.DataFrame:
    if not 1 <= row_limit <= PREVIEW_ROW_LIMIT:
        raise ValueError(f"Preview limit must be between 1 and {PREVIEW_ROW_LIMIT}.")
    extension = path.suffix.lower()
    if extension == ".csv":
        return pd.read_csv(path, nrows=row_limit)
    if extension in {".xls", ".xlsx"}:
        return pd.read_excel(path, nrows=row_limit)
    if extension == ".parquet":
        with duckdb.connect(":memory:") as connection:
            return connection.execute(
                "SELECT * FROM read_parquet(?) LIMIT ?",
                [str(path), row_limit],
            ).df()
    raise ValueError(f"No tabular preview is available for {extension or 'this file'}.")


def read_json_file(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def extract_pdf_page(path: Path, page_number: int) -> tuple[int, str]:
    reader = PdfReader(str(path))
    page_count = len(reader.pages)
    if not 1 <= page_number <= page_count:
        raise ValueError(f"PDF page must be between 1 and {page_count}.")
    return page_count, reader.pages[page_number - 1].extract_text() or ""


def format_bytes(size_bytes: int) -> str:
    size = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:,.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:,.1f} GB"


def _file_table(files: list[DataFile]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "File": item.relative_path,
                "Format": item.extension.lstrip(".").upper() or "unknown",
                "Size": format_bytes(item.size_bytes),
                "Last modified": item.modified_at,
            }
            for item in files
        ]
    )


def _show_raw_preview(raw_directory: Path, files: list[DataFile]) -> None:
    if not files:
        st.info("No original files were found in data/raw.")
        return

    selected = st.selectbox(
        "Original file to preview",
        [item.relative_path for item in files],
        key="project_data_lab_raw_file",
    )
    path = resolve_data_file(raw_directory, selected)
    extension = path.suffix.lower()

    if extension in {".csv", ".xls", ".xlsx"}:
        try:
            dataframe = read_preview_file(path)
        except (
            OSError,
            ValueError,
            UnicodeError,
            ImportError,
            pd.errors.ParserError,
            xlrd.biffh.XLRDError,
        ) as error:
            st.error(f"Could not preview {selected}: {error}")
            return
        st.caption("Read-only preview · up to 200 rows")
        st.dataframe(dataframe, width="stretch", hide_index=True)
    elif extension == ".pdf":
        try:
            page_count, _ = extract_pdf_page(path, 1)
            page_number = st.selectbox(
                "PDF page",
                options=list(range(1, page_count + 1)),
                format_func=lambda page: f"Page {page} of {page_count}",
                key="project_data_lab_pdf_page",
            )
            _, text = extract_pdf_page(path, page_number)
        except (OSError, ValueError, PdfReadError) as error:
            st.error(f"Could not extract text from {selected}: {error}")
            return
        if text.strip():
            st.text_area("Extracted PDF text", value=text, height=320)
        else:
            st.info("No extractable text was found on this PDF page.")
    else:
        st.info("Raw previews are available for CSV, Excel, and PDF files.")


def _show_database_tab(database_path: Path, database_info: DatabaseInfo | None) -> None:
    if database_info is None:
        st.error("The configured DuckDB file could not be opened read-only.")
        return

    st.subheader("DuckDB tables")
    st.caption(
        f"Database: `{database_path}` · schema: "
        f"{', '.join(database_info.schemas) or 'none'} · "
        f"DuckDB {database_info.duckdb_version}"
    )
    table_summary = pd.DataFrame(
        [
            {
                "Schema": table.schema,
                "Source": source_for_table(table.name),
                "Table": table.name,
                "Type": table.table_type,
                "Frequency": frequency_for_table(table) or "Unclassified",
                "Rows": table.row_count,
                "Columns": len(table.columns),
            }
            for table in database_info.tables
        ]
    )
    st.dataframe(table_summary, width="stretch", hide_index=True)
    if not database_info.tables:
        st.info("No user tables were found in this DuckDB database.")
        return

    source_selection = st.selectbox(
        "Data source",
        DATA_SOURCES,
        key="project_data_lab_source",
    )
    source_tables = [
        table
        for table in database_info.tables
        if source_selection == "All Sources"
        or source_for_table(table.name) == source_selection
    ]
    frequency_selection = st.selectbox(
        "Reporting frequency",
        REPORTING_FREQUENCIES,
        index=REPORTING_FREQUENCIES.index("Monthly"),
        key="project_data_lab_frequency",
    )
    frequency_tables = [
        table
        for table in source_tables
        if frequency_for_table(table) == frequency_selection
    ]
    if frequency_selection == "Weekly" and not frequency_tables:
        frequency_tables = [
            table
            for table in source_tables
            if frequency_for_table(table) == "Daily"
        ]
    all_frequencies = sorted(
        {
            frequency_for_table(table)
            for table in source_tables
            if frequency_for_table(table)
        }
    )

    selected_table = None
    selected_label = ""
    selected_period = None
    selected_week = None
    if not frequency_tables:
        if source_selection == "Vidyut PRAVAH":
            st.info(
                "No Vidyut PRAVAH records are stored in this database. "
                "The public dashboard currently exposes current/previous-day "
                "summaries, but a documented historical API or download was "
                "not verified; see the availability report."
            )
        elif frequency_selection == "Yearly":
            st.info(
                f"No yearly records are stored for {source_selection}. "
                "Monthly records are not summed to manufacture annual "
                "source data."
            )
        elif frequency_selection == "Weekly" and not any(
            frequency_for_table(table) == "Daily" for table in source_tables
        ):
            st.info(
                f"No weekly or daily source records are available for "
                f"{source_selection}; weekly aggregation cannot be calculated."
            )
        elif all_frequencies:
            st.info(
                f"{frequency_selection} records are not available for "
                f"{source_selection}. Frequencies present in this database: "
                f"{', '.join(all_frequencies)}."
            )
        else:
            st.info("No source records with a recognized reporting period are available.")
    else:
        periods_by_table = {
            table: _period_values(
                database_path,
                table,
                "Daily" if frequency_selection == "Weekly" else frequency_selection,
            )
            for table in frequency_tables
        }
        selectable_tables = frequency_tables
        if frequency_selection == "Daily":
            period_values = sorted(
                {
                    period
                    for period_map in periods_by_table.values()
                    for period in period_map
                }
            )
            if not period_values:
                st.info("No daily dates are recorded for the selected source.")
            else:
                selected_date = st.date_input(
                    "Reporting date",
                    value=date.fromisoformat(period_values[0]),
                    min_value=date.fromisoformat(period_values[0]),
                    max_value=date.fromisoformat(period_values[-1]),
                    key="project_data_lab_daily_date",
                )
                selected_period = selected_date.isoformat()
                if selected_period not in period_values:
                    st.info(
                        f"No {source_selection} daily report exists for "
                        f"{selected_period}. Choose a date with stored records."
                    )
                    selectable_tables = []
                else:
                    selectable_tables = [
                        table
                        for table in frequency_tables
                        if selected_period in periods_by_table[table]
                    ]
        elif frequency_selection == "Weekly":
            weekly_ranges = _complete_week_ranges(
                database_path, frequency_tables
            )
            if not weekly_ranges:
                st.info(
                    "No complete seven-day reporting week is available for "
                    f"{source_selection} in this database. A weekly result is "
                    "not calculated because the underlying daily coverage is "
                    "incomplete. Available source frequencies: "
                    f"{', '.join(all_frequencies) or 'none'}."
                )
                selectable_tables = []
            else:
                selected_week_label = st.selectbox(
                    "Complete reporting week",
                    list(weekly_ranges),
                    key="project_data_lab_week",
                )
                selected_week = weekly_ranges[selected_week_label]
                st.caption(
                    f"Selected date range: {selected_week[0].isoformat()} "
                    f"to {selected_week[1].isoformat()} (inclusive). "
                    "Showing the underlying source records, not a fabricated "
                    "source-published weekly report."
                )
                selectable_tables = [
                    table
                    for table in frequency_tables
                    if selected_week_label
                    in _complete_week_ranges(database_path, [table])
                ]
        elif frequency_selection == "Monthly":
            available_months = sorted(
                {
                    period
                    for period_map in periods_by_table.values()
                    for period in period_map
                }
            )
            if not available_months:
                st.info("No monthly reporting periods are recorded.")
                selectable_tables = []
            else:
                available_years = sorted(
                    {period[:4] for period in available_months}
                )
                year_columns = st.columns(2)
                with year_columns[0]:
                    selected_year = st.selectbox(
                        "Reporting year",
                        available_years,
                        key="project_data_lab_month_year",
                    )
                year_months = [
                    period
                    for period in available_months
                    if period.startswith(f"{selected_year}-")
                ]
                month_names = {
                    period: datetime.strptime(period, "%Y-%m").strftime("%B")
                    for period in year_months
                }
                with year_columns[1]:
                    selected_period = st.selectbox(
                        "Reporting month",
                        year_months,
                        format_func=lambda period: month_names[period],
                        key="project_data_lab_month",
                    )
                selectable_tables = [
                    table
                    for table in frequency_tables
                    if selected_period in periods_by_table[table]
                ]
        else:
            years = sorted(
                {
                    period
                    for period_map in periods_by_table.values()
                    for period in period_map
                }
            )
            if not years:
                st.info(
                    f"No yearly records are stored for {source_selection}. "
                    "Monthly records are not summed to manufacture annual "
                    "source data."
                )
                selectable_tables = []
            else:
                selected_period = st.selectbox(
                    "Reporting year",
                    years,
                    key="project_data_lab_year",
                )
                selectable_tables = [
                    table
                    for table in frequency_tables
                    if selected_period in periods_by_table[table]
                ]

        if selectable_tables:
            table_by_label = {
                f"{source_for_table(table.name)} · {table.schema}.{table.name}": table
                for table in selectable_tables
            }
            selected_label = st.selectbox(
                "Dataset / table",
                list(table_by_label),
                format_func=lambda label: (
                    f"{label} · {table_by_label[label].row_count:,} total rows"
                ),
                key="project_data_lab_table",
            )
            selected_table = table_by_label[selected_label]
            st.caption(
                f"Original source: {source_for_table(selected_table.name)} · "
                + (
                    "Daily source observations shown for a GridPulse-calculated "
                    "complete-week window."
                    if frequency_selection == "Weekly"
                    else f"Reporting frequency: {frequency_selection}."
                )
            )

    if selected_table is not None:
        period_column = period_column_for_table(selected_table)
        selected_raw_period = (
            periods_by_table[selected_table].get(selected_period)
            if selected_period is not None
            else None
        )
    schema_frame = pd.DataFrame(
        [
            {
                "Column": column.name,
                "Data type": column.data_type,
                "Nullable": column.nullable,
                "Position": column.ordinal_position,
            }
            for column in selected_table.columns
        ]
    ) if selected_table is not None else pd.DataFrame()
    if selected_table is not None:
        st.markdown("#### Schema")
        st.dataframe(schema_frame, width="stretch", hide_index=True)

        preview_limit = st.number_input(
            "Preview rows",
            min_value=1,
            max_value=PREVIEW_ROW_LIMIT,
            value=100,
            step=25,
            key="project_data_lab_preview_limit",
        )
        preview = read_period_preview(
            database_path,
            selected_table.schema,
            selected_table.name,
            period_column,
            int(preview_limit),
            period_value=selected_raw_period,
            start_date=selected_week[0] if selected_week else None,
            end_date=selected_week[1] if selected_week else None,
        )
        if source_selection == "All Sources":
            preview.insert(0, "Original source", source_for_table(selected_table.name))
        st.markdown("#### Processed records")
        st.dataframe(preview, width="stretch", hide_index=True)
        st.caption(
            f"Showing {len(preview):,} matching preview rows; "
            f"{selected_table.row_count:,} rows total in this table."
        )

    st.markdown("#### Export")
    export_format = st.selectbox(
        "Table export format",
        EXPORT_FORMATS,
        key="project_data_lab_export_format",
    )
    if st.button("Prepare table export", key="project_data_lab_prepare_export"):
        if selected_table is None:
            st.info("Select an available source, frequency, period, and table first.")
        else:
            try:
                payload, filename, mime_type = export_table(
                    database_path,
                    selected_table.schema,
                    selected_table.name,
                    export_format,
                )
            except (duckdb.Error, OSError, ValueError, ImportError) as error:
                st.error(f"Could not export {selected_label}: {error}")
            else:
                st.session_state["project_data_lab_export"] = (
                    selected_label,
                    export_format,
                    payload,
                    filename,
                    mime_type,
                )

    prepared = st.session_state.get("project_data_lab_export")
    if prepared and prepared[:2] == (selected_label, export_format):
        _, _, payload, filename, mime_type = prepared
        st.download_button(
            "Download table export",
            data=payload,
            file_name=filename,
            mime=mime_type,
            key="project_data_lab_download_table",
        )

    st.markdown("#### Complete database")
    try:
        database_bytes = read_database_copy(database_path)
    except OSError as error:
        st.error(f"Could not read the DuckDB file for download: {error}")
    else:
        st.download_button(
            "Download a copy of the complete DuckDB database",
            data=database_bytes,
            file_name=database_path.name,
            mime="application/octet-stream",
            key="project_data_lab_download_database",
        )


def _show_source_comparison(
    database_path: Path, database_info: DatabaseInfo
) -> None:
    st.subheader("Source coverage and comparison")
    st.caption(
        "Published measures are shown in source-specific panels. Unlike metrics "
        "or reporting periods are not merged or added together."
    )
    coverage_rows = []
    for source in DATA_SOURCES[:-1]:
        source_tables = [
            table
            for table in database_info.tables
            if source_for_table(table.name) == source
        ]
        if not source_tables:
            detail = (
                "No records in DuckDB; public dashboard exposes current/previous "
                "day, but historical API/download is not verified."
                if source == "Vidyut PRAVAH"
                else "No source tables in DuckDB."
            )
            coverage_rows.append(
                {"Source": source, "Dataset": "—", "Frequency": "—", "Stored period": detail}
            )
            continue
        for table in source_tables:
            frequency = frequency_for_table(table) or "Unclassified"
            periods = _period_values(database_path, table, frequency)
            coverage_rows.append(
                {
                    "Source": source,
                    "Dataset": table.name,
                    "Frequency": frequency,
                    "Stored period": (
                        ", ".join(sorted(periods))
                        if periods
                        else "No period values"
                    ),
                }
            )
    st.dataframe(
        pd.DataFrame(coverage_rows), width="stretch", hide_index=True
    )
    st.info(
        "No cross-source values are directly comparable in the current stored "
        "periods. CEA energy supplied/required (MU), CEA peak demand/met (MW), "
        "and NPP generation (MU/GWh) are separate measures. Generation is not "
        "electricity supplied."
    )

    chart_template = (
        "plotly_white"
        if st.session_state.get("ui_theme", "Dark") == "Light"
        else "plotly_dark"
    )
    energy_table = next(
        (table for table in database_info.tables if table.name == "cea_energy"),
        None,
    )
    if energy_table is not None:
        energy = read_table_preview(
            database_path, energy_table.schema, energy_table.name, limit=500
        )
        states = energy.loc[
            (energy["geography_type"] == "state_or_ut")
            & energy["energy_requirement_current"].notna()
        ]
        st.markdown("#### CEA · monthly energy position")
        st.caption(
            f"Published {energy_table.name} · "
            f"{', '.join(_period_values(database_path, energy_table, 'Monthly'))} · "
            "MU. This is not daily energy consumption."
        )
        if not states.empty:
            chart_data = states.sort_values(
                "energy_requirement_current", ascending=False
            )
            figure = px.bar(
                chart_data,
                x="geography",
                y=["energy_requirement_current", "energy_supplied_current"],
                barmode="group",
                labels={
                    "geography": "State / UT",
                    "value": "Energy (MU)",
                    "variable": "Published measure",
                },
                title="CEA energy requirement and energy supplied",
            )
            figure.update_layout(template=chart_template)
            st.plotly_chart(figure, width="stretch")
            st.dataframe(
                states[
                    [
                        "geography",
                        "reporting_month",
                        "energy_requirement_current",
                        "energy_supplied_current",
                        "energy_not_supplied_current",
                        "measurement_unit",
                    ]
                ],
                width="stretch",
                hide_index=True,
            )

    peak_table = next(
        (table for table in database_info.tables if table.name == "cea_peak"),
        None,
    )
    if peak_table is not None:
        peak = read_table_preview(
            database_path, peak_table.schema, peak_table.name, limit=500
        )
        states = peak.loc[
            (peak["geography_type"] == "state_or_ut")
            & peak["peak_demand_current"].notna()
        ]
        st.markdown("#### CEA · monthly peak position")
        st.caption(
            f"Published {peak_table.name} · "
            f"{', '.join(_period_values(database_path, peak_table, 'Monthly'))} "
            "· MW. Peak demand is power, not energy."
        )
        if not states.empty:
            chart_data = states.sort_values("peak_demand_current", ascending=False)
            figure = px.bar(
                chart_data,
                x="geography",
                y=["peak_demand_current", "peak_met_current"],
                barmode="group",
                labels={
                    "geography": "State / UT",
                    "value": "Peak power (MW)",
                    "variable": "Published measure",
                },
                title="CEA peak demand and peak met",
            )
            figure.update_layout(template=chart_template)
            st.plotly_chart(figure, width="stretch")
            st.dataframe(
                states[
                    [
                        "geography",
                        "reporting_month",
                        "peak_demand_current",
                        "peak_met_current",
                        "peak_demand_not_met_current",
                        "measurement_unit",
                    ]
                ],
                width="stretch",
                hide_index=True,
            )

    fuel_table = next(
        (
            table
            for table in database_info.tables
            if table.name == "npp_daily_fuel_generation"
        ),
        None,
    )
    if fuel_table is not None:
        fuel = read_table_preview(
            database_path, fuel_table.schema, fuel_table.name, limit=500
        )
        fuel_categories = fuel.loc[fuel["record_type"] == "fuel_category"]
        st.markdown("#### NPP · daily fuel generation")
        st.caption(
            f"Published NPP daily report · "
            f"{', '.join(_period_values(database_path, fuel_table, 'Daily'))} "
            "· actual generation in MU. Category subtotals are excluded from "
            "the chart to avoid counting the same generation twice."
        )
        if not fuel_categories.empty:
            figure = px.bar(
                fuel_categories,
                x="fuel_category",
                y="today_actual_mu",
                labels={
                    "fuel_category": "Published fuel category",
                    "today_actual_mu": "Actual generation (MU)",
                },
                title="NPP actual generation by published fuel category",
            )
            figure.update_layout(template=chart_template)
            st.plotly_chart(figure, width="stretch")
            st.dataframe(
                fuel_categories[
                    [
                        "reporting_date",
                        "fuel_group",
                        "fuel_category",
                        "today_actual_mu",
                        "source_publisher",
                    ]
                ],
                width="stretch",
                hide_index=True,
            )

    monthly_table = next(
        (table for table in database_info.tables if table.name == "npp_generation"),
        None,
    )
    if monthly_table is not None:
        monthly = read_table_preview(
            database_path, monthly_table.schema, monthly_table.name, limit=500
        )
        st.markdown("#### NPP · monthly actual generation")
        st.caption(
            "Source rows retained at their published hierarchy. No sum is "
            "calculated across station, fuel, sector, or summary rows."
        )
        display_columns = [
            column
            for column in (
                "reporting_period",
                "state",
                "record_type",
                "record_name",
                "fuel_category",
                "monthly_actual_generation_gwh",
                "source_publisher",
            )
            if column in monthly.columns
        ]
        st.dataframe(
            monthly[display_columns].head(100),
            width="stretch",
            hide_index=True,
        )


def _show_processed_preview(
    project_root: Path, processed_directory: Path, files: list[DataFile]
) -> None:
    if not files:
        st.info("No files were found in data/processed.")
        return
    selected = st.selectbox(
        "Processed output to inspect",
        [item.relative_path for item in files],
        key="project_data_lab_processed_file",
    )
    path = resolve_data_file(processed_directory, selected)
    extension = path.suffix.lower()

    if extension in {".csv", ".xls", ".xlsx", ".parquet"}:
        try:
            dataframe = read_preview_file(path)
        except (
            OSError,
            ValueError,
            UnicodeError,
            ImportError,
            pd.errors.ParserError,
            xlrd.biffh.XLRDError,
            duckdb.Error,
        ) as error:
            st.error(f"Could not preview {selected}: {error}")
        else:
            st.caption("Read-only preview · up to 200 rows")
            st.dataframe(dataframe, width="stretch", hide_index=True)
    elif extension == ".json":
        try:
            document = read_json_file(path)
        except (OSError, json.JSONDecodeError, UnicodeError) as error:
            st.error(f"Could not read {selected}: {error}")
        else:
            st.json(document, expanded=False)
    elif extension in {".duckdb", ".db"}:
        st.info("Use the DuckDB Tables tab to inspect tables in this database.")
    else:
        st.info("This file is listed above; no in-app preview is available.")

    metadata_directory = project_root / "data" / "catalogue"
    metadata_files = list_data_files(metadata_directory)
    if metadata_files:
        st.markdown("#### Processing metadata")
        st.caption("Catalogue, ingestion logs, and quality reports from data/catalogue.")
        selected_metadata = st.selectbox(
            "Metadata document",
            [item.relative_path for item in metadata_files],
            key="project_data_lab_metadata_file",
        )
        metadata_path = resolve_data_file(metadata_directory, selected_metadata)
        try:
            document = read_json_file(metadata_path)
        except (OSError, json.JSONDecodeError, UnicodeError) as error:
            st.error(f"Could not read {selected_metadata}: {error}")
        else:
            st.json(document, expanded=False)


def render_project_data_lab(project_root: Path, database_path: Path) -> None:
    project_root = project_root.resolve()
    raw_directory = project_root / "data" / "raw"
    processed_directory = project_root / "data" / "processed"
    raw_files = list_data_files(raw_directory)
    processed_files = list_data_files(processed_directory)
    database_info = None
    database_error = None
    try:
        database_info = get_database_info(database_path)
    except (duckdb.Error, OSError, ValueError) as error:
        database_error = error

    st.title("Project Data Laboratory")
    st.caption(
        "Internal, read-only project demonstration of source files, "
        "processed outputs, and the DuckDB schema."
    )
    if database_error is not None:
        st.warning(f"DuckDB summary unavailable: {database_error}")

    total_rows = (
        sum(table.row_count for table in database_info.tables)
        if database_info is not None
        else 0
    )
    summary_columns = st.columns(4)
    summary_columns[0].metric(
        "Database size",
        format_bytes(database_info.size_bytes) if database_info else "Unavailable",
    )
    summary_columns[1].metric(
        "Database tables", len(database_info.tables) if database_info else 0
    )
    summary_columns[2].metric("Rows across tables", f"{total_rows:,}")
    summary_columns[3].metric(
        "Raw / processed files",
        f"{len(raw_files):,} / {len(processed_files):,}",
    )

    database_tab, comparison_tab, raw_tab, processed_tab = st.tabs(
        ["DuckDB Tables", "Source Comparison", "Raw Data", "Processed Outputs"]
    )
    with database_tab:
        _show_database_tab(database_path, database_info)
    with comparison_tab:
        if database_info is None:
            st.error("Source comparison requires the configured DuckDB database.")
        else:
            _show_source_comparison(database_path, database_info)
    with raw_tab:
        st.subheader("Original source files")
        st.caption("Files are opened read-only; the originals are never modified.")
        if raw_files:
            st.dataframe(_file_table(raw_files), width="stretch", hide_index=True)
        _show_raw_preview(raw_directory, raw_files)
    with processed_tab:
        st.subheader("Processed files and datasets")
        st.caption(
            "These are the current files under data/processed; previews are read-only."
        )
        if processed_files:
            st.dataframe(
                _file_table(processed_files),
                width="stretch",
                hide_index=True,
            )
        _show_processed_preview(project_root, processed_directory, processed_files)
