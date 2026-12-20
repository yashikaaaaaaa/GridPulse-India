
import argparse
import hashlib
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse
from html.parser import HTMLParser

import pandas as pd
import requests


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
CATALOGUE_DIR = ROOT / "data" / "catalogue"

RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
CATALOGUE_DIR.mkdir(parents=True, exist_ok=True)

PORTAL_URL = "https://npp.gov.in/dgrReports"
PUBLISHER = "Central Electricity Authority / National Power Portal"
SHEET_NAME = "CategoryWiseFuelWiseGeneration."

LONG_OUTPUT = PROCESSED_DIR / "npp_daily_fuel_history.csv"
SERIES_OUTPUT = PROCESSED_DIR / "npp_daily_generation_timeseries.csv"
QUALITY_OUTPUT = CATALOGUE_DIR / "npp_daily_fuel_history_quality.json"

XLS_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")

REQUIRED_CATEGORIES = {
    "COAL",
    "LIGNITE",
    "NATURAL GAS",
    "DIESEL",
    "HIGH SPEED DIESEL",
    "NAPTHA",
    "NUCLEAR",
    "HYDRO",
}


# ============================================================
# 2. HTML LINK EXTRACTION
# ============================================================

class LinkParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return

        attributes = dict(attrs)
        href = attributes.get("href")

        if href:
            self.links.append(unescape(href))


# ============================================================
# 3. BASIC HELPERS
# ============================================================

def number(value):

    if pd.isna(value):
        return None

    try:
        cleaned = str(value).replace(",", "").strip()

        if cleaned in {"", "-", "NA", "N/A"}:
            return None

        return float(cleaned)

    except (ValueError, TypeError):
        return None


def clean_text(value):

    if pd.isna(value):
        return ""

    return str(value).strip().upper()


def save_csv_safely(data, destination):

    temporary = destination.with_name(
        destination.stem + ".tmp" + destination.suffix
    )

    data.to_csv(temporary, index=False)

    if not temporary.exists() or temporary.stat().st_size == 0:
        raise RuntimeError(f"CSV validation failed: {destination}")

    os_replace = __import__("os").replace
    os_replace(temporary, destination)


# ============================================================
# 4. GET HISTORICAL DGR17 DOWNLOAD LINK
# ============================================================

def discover_report_link(session, report_date):

    page = session.get(PORTAL_URL, timeout=60)
    page.raise_for_status()

    html = page.text

    # Obtain the form's hidden fields, including CSRF token.
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")

    form = soup.find("form", action=re.compile("dgrReports", re.I))

    if form is None:
        form = soup.find("form")

    if form is None:
        raise RuntimeError("Historical report form was not found.")

    form_action = form.get("action") or PORTAL_URL
    post_url = urljoin(PORTAL_URL, form_action)

    form_data = {}

    for element in form.find_all("input"):

        name = element.get("name")

        if not name:
            continue

        if element.get("type", "").lower() == "hidden":
            form_data[name] = element.get("value", "")

    csrf = form_data.get("_csrf")

    if not csrf:
        raise RuntimeError("CSRF token was not found in the report form.")

    requested_date = report_date.strftime("%d-%m-%Y")

    form_data["dg_date"] = requested_date

    response = session.post(
        post_url,
        data=form_data,
        headers={"Referer": PORTAL_URL},
        timeout=60,
    )

    response.raise_for_status()

    if response.status_code != 200:
        raise RuntimeError(
            f"Historical page returned HTTP {response.status_code}"
        )

    parser = LinkParser()
    parser.feed(response.text)

    expected_filename_date = report_date.strftime("%Y-%m-%d")

    candidates = []

    for href in parser.links:

        absolute_url = urljoin(response.url, href)
        parsed_path = urlparse(absolute_url).path
        filename = parsed_path.split("/")[-1]

        if not filename.lower().endswith(".xls"):
            continue

        if not re.search(
            rf"dgr17-{re.escape(expected_filename_date)}\.xls$",
            filename,
            re.I,
        ):
            continue

        if "/public-reports/cea/daily/dgr/" not in parsed_path:
            continue

        candidates.append(absolute_url)

    if not candidates:
        return None

    return candidates[0]


# ============================================================
# 5. DOWNLOAD AND VALIDATE WORKBOOK
# ============================================================

def download_report(session, report_date):

    date_text = report_date.strftime("%d-%m-%Y")

    filename = (
        f"npp_daily_fuel_generation_dgr17_{date_text}.xls"
    )

    destination = RAW_DIR / filename

    if destination.exists():

        existing = destination.read_bytes()

        if (
            len(existing) > 1000
            and existing.startswith(XLS_SIGNATURE)
        ):
            print("Already downloaded:", filename)
            return destination

        print("Existing file failed validation. Downloading again.")

    report_url = discover_report_link(session, report_date)

    if report_url is None:
        print("REPORT NOT AVAILABLE:", date_text)
        return None

    response = session.get(report_url, timeout=60)
    response.raise_for_status()

    content = response.content

    if len(content) < 1000:
        raise RuntimeError("Downloaded workbook is unexpectedly small.")

    if not content.startswith(XLS_SIGNATURE):
        raise RuntimeError("Downloaded file is not a valid XLS workbook.")

    destination.write_bytes(content)

    print(
        "DOWNLOADED:",
        filename,
        "|",
        len(content),
        "bytes",
    )

    return destination


# ============================================================
# 6. EXTRACT DATA USING THE EXISTING PROCESSOR'S RULES
# ============================================================

def process_workbook(file_path, report_date):

    workbook = pd.ExcelFile(file_path)

    if SHEET_NAME not in workbook.sheet_names:
        raise ValueError(f"Missing expected sheet: {SHEET_NAME}")

    df = pd.read_excel(
        workbook,
        sheet_name=SHEET_NAME,
        header=None,
    )

    if df.empty or len(df.columns) < 11:
        raise ValueError("Workbook has an invalid structure.")

    expected_heading = report_date.strftime("%d-%b-%Y").upper()

    workbook_text = " ".join(
        str(value)
        for value in df.astype(object).where(pd.notna(df), "").values.flatten()
    ).upper()

    if expected_heading not in workbook_text:
        raise ValueError(
            f"Workbook heading does not confirm {expected_heading}"
        )

    measurement_columns = {
        4: "monitored_capacity_mw",
        5: "today_program_mu",
        6: "today_actual_mu",
        7: "current_month_program_mu",
        8: "current_month_actual_mu",
        9: "fy_program_mu",
        10: "fy_actual_mu",
    }

    records = []
    current_group = None

    for excel_index, row in df.iterrows():

        category = clean_text(row.iloc[1])

        if not category:
            continue

        if not any(character.isalpha() for character in category):
            continue

        measurements = [
            number(value)
            for value in row.iloc[4:11]
        ]

        has_measurements = any(
            value is not None for value in measurements
        )

        if category in {"THERMAL", "NUCLEAR", "HYDRO"}:

            if not has_measurements:
                current_group = category
                continue

        if not has_measurements:
            continue

        numeric_values = {
            column_name: number(row.iloc[column_index])
            for column_index, column_name
            in measurement_columns.items()
        }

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

        records.append({
            "reporting_date": report_date.isoformat(),
            "fuel_group": fuel_group,
            "fuel_category": category,
            "record_type": record_type,
            **numeric_values,
            "source_file": file_path.name,
            "source_sheet": SHEET_NAME,
            "source_publisher": PUBLISHER,
            "source_url": (
                "https://npp.gov.in/public-reports/cea/daily/dgr/"
                f"{report_date.strftime('%d-%m-%Y')}/"
                f"dgr17-{report_date.strftime('%Y-%m-%d')}.xls"
            ),
            "sha256": hashlib.sha256(
                file_path.read_bytes()
            ).hexdigest(),
        })

    result = pd.DataFrame(records)

    if result.empty:
        raise ValueError("No generation records extracted.")

    categories = set(
        result.loc[
            result["record_type"] == "fuel_category",
            "fuel_category",
        ]
    )

    missing = REQUIRED_CATEGORIES - categories

    if missing:
        raise ValueError(
            f"Missing required categories: {sorted(missing)}"
        )

    if len(categories) != len(REQUIRED_CATEGORIES):
        raise ValueError(
            "Unexpected number of fuel categories."
        )

    national = result[
        result["record_type"] == "national_total"
    ]

    if len(national) != 1:
        raise ValueError("Expected exactly one national total.")

    if national.iloc[0]["today_actual_mu"] is None:
        raise ValueError("National daily actual generation is missing.")

    return result


# ============================================================
# 7. CREATE FORECASTING SERIES
# ============================================================

def create_daily_series(all_records):

    series = []

    for report_date, group in all_records.groupby("reporting_date"):

        national = group[
            group["record_type"] == "national_total"
        ]

        if len(national) != 1:
            continue

        row = {
            "reporting_date": report_date,
            "national_total_mu": national.iloc[0]["today_actual_mu"],
        }

        fuel_records = group[
            group["record_type"] == "fuel_category"
        ]

        for _, fuel in fuel_records.iterrows():

            column_name = (
                fuel["fuel_category"]
                .lower()
                .replace(" ", "_")
                + "_mu"
            )

            row[column_name] = fuel["today_actual_mu"]

        series.append(row)

    result = pd.DataFrame(series)

    if result.empty:
        raise ValueError("No valid daily national totals were produced.")

    result["reporting_date"] = pd.to_datetime(
        result["reporting_date"]
    )

    result = result.sort_values("reporting_date")

    result["reporting_date"] = (
        result["reporting_date"].dt.strftime("%Y-%m-%d")
    )

    return result


# ============================================================
# 8. MAIN COLLECTION WORKFLOW
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Collect historical NPP DGR17 fuel generation reports."
    )

    parser.add_argument(
        "--start-date",
        required=True,
        help="Start date in YYYY-MM-DD format.",
    )

    parser.add_argument(
        "--end-date",
        required=True,
        help="End date in YYYY-MM-DD format.",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=0.75,
        help="Delay between report requests in seconds.",
    )

    args = parser.parse_args()

    start_date = date.fromisoformat(args.start_date)
    end_date = date.fromisoformat(args.end_date)

    if start_date > end_date:
        raise ValueError("Start date must not be after end date.")

    total_days = (end_date - start_date).days + 1

    print("=" * 70)
    print("GRIDPULSE INDIA - HISTORICAL NPP FUEL DATA COLLECTION")
    print("=" * 70)

    print("Start:", start_date)
    print("End:", end_date)
    print("Calendar days:", total_days)

    session = requests.Session()

    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 GridPulseIndia historical data research"
        )
    })

    all_records = []
    successful_dates = []
    missing_dates = []
    failed_dates = []

    current_date = start_date
    counter = 0

    while current_date <= end_date:

        counter += 1

        print(
            f"\n[{counter}/{total_days}]",
            current_date.isoformat(),
        )

        try:

            workbook_path = download_report(
                session,
                current_date,
            )

            if workbook_path is None:
                missing_dates.append(current_date.isoformat())
                current_date += timedelta(days=1)
                time.sleep(args.delay)
                continue

            records = process_workbook(
                workbook_path,
                current_date,
            )

            all_records.extend(records.to_dict("records"))
            successful_dates.append(current_date.isoformat())

            print(
                "VALIDATED:",
                len(records),
                "records",
            )

        except Exception as error:

            failed_dates.append({
                "date": current_date.isoformat(),
                "error": str(error),
            })

            print("FAILED:", str(error))

        current_date += timedelta(days=1)
        time.sleep(args.delay)

    if not all_records:
        raise RuntimeError(
            "No valid historical reports were collected. "
            "Existing outputs were not replaced."
        )

    long_data = pd.DataFrame(all_records)

    long_data = long_data.sort_values(
        ["reporting_date", "record_type", "fuel_category"]
    )

    series = create_daily_series(long_data)

    # Keep only valid, unique reporting dates.
    if series["reporting_date"].duplicated().any():
        raise ValueError("Duplicate reporting dates in forecast dataset.")

    save_csv_safely(long_data, LONG_OUTPUT)
    save_csv_safely(series, SERIES_OUTPUT)

    quality = {
        "dataset_id": "npp_daily_fuel_history",
        "publisher": PUBLISHER,
        "source_page": PORTAL_URL,
        "collection_started_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "requested_start_date": start_date.isoformat(),
        "requested_end_date": end_date.isoformat(),
        "calendar_days_requested": total_days,
        "successful_report_count": len(successful_dates),
        "missing_report_count": len(missing_dates),
        "failed_report_count": len(failed_dates),
        "successful_dates": successful_dates,
        "missing_dates": missing_dates,
        "failed_dates": failed_dates,
        "daily_series_rows": len(series),
        "national_total_column": "national_total_mu",
        "measurement_unit": "MU (million units)",
        "historical_reports_are_not_live_telemetry": True,
        "outputs": [
            str(LONG_OUTPUT.relative_to(ROOT)),
            str(SERIES_OUTPUT.relative_to(ROOT)),
        ],
    }

    temporary_quality = QUALITY_OUTPUT.with_suffix(".tmp.json")

    temporary_quality.write_text(
        json.dumps(quality, indent=4),
        encoding="utf-8",
    )

    temporary_quality.replace(QUALITY_OUTPUT)

    print("\n" + "=" * 70)
    print("HISTORICAL COLLECTION FINISHED")
    print("=" * 70)

    print("Successful reports:", len(successful_dates))
    print("Missing reports:", len(missing_dates))
    print("Failed reports:", len(failed_dates))
    print("Forecasting rows:", len(series))

    print("\nForecasting dataset preview:")
    print(series.head(10).to_string(index=False))

    print("\nOUTPUT FILES")
    print(LONG_OUTPUT)
    print(SERIES_OUTPUT)
    print(QUALITY_OUTPUT)


if __name__ == "__main__":
    main()
