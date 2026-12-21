from __future__ import annotations

import json
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError
import xlrd


PREVIEW_ROW_LIMIT = 500
EXPORT_FORMATS = ("CSV", "Excel", "JSON", "Parquet")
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
                "Table": table.name,
                "Type": table.table_type,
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

    table_by_label = {
        f"{table.schema}.{table.name}": table for table in database_info.tables
    }
    selected_label = st.selectbox(
        "Table to inspect",
        list(table_by_label),
        format_func=lambda label: (
            f"{label} · {table_by_label[label].row_count:,} rows"
        ),
        key="project_data_lab_table",
    )
    selected_table = table_by_label[selected_label]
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
    )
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
    preview = read_table_preview(
        database_path,
        selected_table.schema,
        selected_table.name,
        int(preview_limit),
    )
    st.markdown("#### Processed records")
    st.dataframe(preview, width="stretch", hide_index=True)
    st.caption(
        f"Showing {len(preview):,} of {selected_table.row_count:,} rows."
    )

    st.markdown("#### Export")
    export_format = st.selectbox(
        "Table export format",
        EXPORT_FORMATS,
        key="project_data_lab_export_format",
    )
    if st.button("Prepare table export", key="project_data_lab_prepare_export"):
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

    database_tab, raw_tab, processed_tab = st.tabs(
        ["DuckDB Tables", "Raw Data", "Processed Outputs"]
    )
    with database_tab:
        _show_database_tab(database_path, database_info)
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
