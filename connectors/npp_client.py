
from pathlib import Path
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone
from io import BytesIO
import hashlib
import json
import re

import pandas as pd
import requests
from bs4 import BeautifulSoup


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT / "data" / "raw"
CATALOGUE_DIR = ROOT / "data" / "catalogue"

PORTAL_URL = "https://npp.gov.in/publishedReports"

LOG_FILE = CATALOGUE_DIR / "npp_ingestion_log.json"


REPORTS = {

    # Daily report 02:
    # Region, State, Sector, Type, Station and Unit-wise Generation
    "daily_generation_detail": {
        "section_keywords": [
            "daily generation reports"
        ],
        "title_keywords": [
            "region wise",
            "state wise",
            "station wise",
            "unit wise",
            "generation report"
        ],
        "date_pattern": (
            r"Daily Generation Reports\s*"
            r"\[?\s*As on\s*(\d{2}-\d{2}-\d{4})"
        ),
        # Separate prefix protects the older incorrectly labelled file.
        "filename_prefix": "npp_daily_generation_detail_dgr2"
    },

    # Daily report 17:
    # Category-wise, Fuel-wise Generation
    "daily_fuel_generation": {
        "section_keywords": [
            "daily generation reports"
        ],
        "title_keywords": [
            "category wise",
            "fuel wise",
            "generation"
        ],
        "date_pattern": (
            r"Daily Generation Reports\s*"
            r"\[?\s*As on\s*(\d{2}-\d{2}-\d{4})"
        ),
        "filename_prefix": "npp_daily_fuel_generation_dgr17"
    },

    # Monthly actual report.
    # Kept separate from monthly tentative reports.
    "monthly_actual_detail": {
        "section_keywords": [
            "monthly reports",
            "actual"
        ],
        "title_keywords": [
            "region wise",
            "state wise",
            "station wise",
            "detail"
        ],
        "date_pattern": (
            r"Monthly Reports\s*ACTUAL\s*"
            r"\[?\s*As on\s*([A-Za-z]{3}-\d{4})"
        ),
        "filename_prefix": "npp_monthly_actual_detail"
    }
}


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    )
}


ALLOWED_HOSTS = {
    "npp.gov.in",
    "www.npp.gov.in",
    "cea.nic.in",
    "www.cea.nic.in"
}


# ============================================================
# 2. TEXT NORMALISATION
# ============================================================

def normalise_text(value):

    return re.sub(
        r"\s+",
        " ",
        str(value or "")
    ).strip().casefold()


# ============================================================
# 3. EXTRACT POSSIBLE DOWNLOAD URL
# ============================================================

def extract_anchor_url(anchor, page_url):

    possible_values = []

    for attribute in [
        "href",
        "data-href",
        "data-url",
        "data-file",
        "data-download",
        "data-download-url"
    ]:

        value = anchor.get(attribute)

        if value:
            possible_values.append(str(value))

    onclick = anchor.get("onclick", "")

    if onclick:

        possible_values.extend(
            re.findall(
                r"""['"]([^'"]+)['"]""",
                onclick
            )
        )

    for value in possible_values:

        value = value.strip()

        if not value or value.startswith("#"):
            continue

        if value.lower().startswith("javascript:"):
            continue

        if value.startswith(("http://", "https://", "/")):

            return urljoin(page_url, value)

    return None


# ============================================================
# 4. IDENTIFY EXCEL LINKS
# ============================================================

def is_excel_anchor(anchor):
    """
    Identify Excel download links.

    IMPORTANT:
    NPP sometimes gives Excel icons the incorrect alt text
    'Download PDF file'.

    Therefore, check the actual URL and image source first.
    """

    href = anchor.get("href", "")
    data_href = anchor.get("data-href", "")
    data_url = anchor.get("data-url", "")
    onclick = anchor.get("onclick", "")

    link_details = " ".join([
        str(href),
        str(data_href),
        str(data_url),
        str(onclick)
    ])

    # First priority: actual Excel file extension.
    if re.search(
        r"\.(xls|xlsx)(?:[?#'\"\s]|$)",
        link_details,
        re.IGNORECASE
    ):
        return True

    # Second priority: Excel icon image.
    for image_tag in anchor.find_all("img"):

        image_source = image_tag.get("src", "")

        if "excel" in image_source.lower():
            return True

    # Third priority: visible text and labels.
    label_parts = [
        anchor.get_text(" ", strip=True),
        anchor.get("title", ""),
        anchor.get("aria-label", "")
    ]

    for image_tag in anchor.find_all("img"):

        label_parts.extend([
            image_tag.get("alt", ""),
            image_tag.get("title", "")
        ])

    label = normalise_text(" ".join(label_parts))

    if "pdf" in label:
        return False

    return bool(
        re.search(r"\b(xls|xlsx|excel)\b", label)
    )


# ============================================================
# 5. FIND REPORT DATE FROM THE OFFICIAL PAGE
# ============================================================

def discover_report_date(page_text, pattern):

    match = re.search(
        pattern,
        page_text,
        flags=re.IGNORECASE
    )

    if not match:

        raise RuntimeError(
            "Could not identify the reporting date on the NPP page."
        )

    return match.group(1).strip()


# ============================================================
# 6. FIND EXCEL LINK INSIDE THE EXACT REPORT ENTRY
# ============================================================

def find_report_excel_link(
    soup,
    page_url,
    title_keywords,
    section_keywords
):

    matching_reports = []

    # First identify the correct report section/card.
    for card in soup.select(".card"):

        header = card.select_one(".card-header")

        if not header:
            continue

        section_text = normalise_text(
            header.get_text(" ", strip=True)
        )

        if not all(
            keyword in section_text
            for keyword in section_keywords
        ):
            continue

        # Inspect individual report entries in this card.
        for report_item in card.find_all("li"):

            report_text = normalise_text(
                report_item.get_text(" ", strip=True)
            )

            if not report_text:
                continue

            # Every configured keyword must appear in this entry.
            if not all(
                keyword in report_text
                for keyword in title_keywords
            ):
                continue

            # Only inspect links inside this exact report entry.
            for anchor in report_item.find_all("a"):

                if not is_excel_anchor(anchor):
                    continue

                download_url = extract_anchor_url(
                    anchor,
                    page_url
                )

                if download_url:

                    matching_reports.append({
                        "title": report_text,
                        "url": download_url
                    })

    if not matching_reports:

        raise RuntimeError(
            "Could not find an Excel link inside the requested "
            "NPP report section and individual report entry. "
            "Section keywords: "
            + ", ".join(section_keywords)
            + ". Report keywords: "
            + ", ".join(title_keywords)
        )

    # Remove repeated references to the same URL.
    unique_matches = {}

    for item in matching_reports:
        unique_matches[item["url"]] = item

    matching_reports = list(unique_matches.values())

    # Do not silently select an arbitrary report.
    if len(matching_reports) > 1:

        details = "\n".join(
            f"- {item['title']}: {item['url']}"
            for item in matching_reports
        )

        raise RuntimeError(
            "Multiple NPP reports matched the requested "
            "keywords. Selection is ambiguous:\n"
            + details
        )

    selected = matching_reports[0]

    print("Matched report:", selected["title"])
    print("Selected Excel URL:", selected["url"])

    return selected["url"]


# ============================================================
# 7. VALIDATE OFFICIAL DOWNLOAD URL
# ============================================================

def validate_download_url(url):

    parsed = urlparse(url)

    if parsed.scheme != "https":

        raise ValueError(
            "Only secure HTTPS download URLs are accepted."
        )

    if parsed.hostname not in ALLOWED_HOSTS:

        raise ValueError(
            f"Unexpected download host: {parsed.hostname}"
        )

    if not re.search(
        r"\.(xls|xlsx)$",
        parsed.path,
        flags=re.IGNORECASE
    ):

        raise ValueError(
            "The discovered URL does not point to an Excel file."
        )


# ============================================================
# 8. NPP CLIENT
# ============================================================

class NPPDataClient:

    def __init__(self):

        self.session = requests.Session()
        self.session.headers.update(HEADERS)

        RAW_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        CATALOGUE_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

    # --------------------------------------------------------
    # 9. LOAD DOWNLOAD HISTORY
    # --------------------------------------------------------

    def load_history(self):

        if not LOG_FILE.exists():
            return []

        with LOG_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:

            history = json.load(file)

        if not isinstance(history, list):

            raise ValueError(
                "NPP ingestion history is invalid."
            )

        return history

    # --------------------------------------------------------
    # 10. SAVE DOWNLOAD HISTORY
    # --------------------------------------------------------

    def save_history(self, history):

        with LOG_FILE.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                history,
                file,
                indent=4,
                ensure_ascii=False
            )

    # --------------------------------------------------------
    # 11. READ THE OFFICIAL NPP PAGE
    # --------------------------------------------------------

    def get_portal_page(self):

        print("\nConnecting to National Power Portal...")

        response = self.session.get(
            PORTAL_URL,
            timeout=45
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        page_text = soup.get_text(
            " ",
            strip=True
        )

        if not page_text:

            raise RuntimeError(
                "NPP returned an empty report page."
            )

        print("NPP report catalogue opened successfully.")

        return soup, page_text

    # --------------------------------------------------------
    # 12. DISCOVER A SPECIFIC REPORT
    # --------------------------------------------------------

    def discover_report(
        self,
        report_type,
        soup,
        page_text
    ):

        if report_type not in REPORTS:

            raise ValueError(
                f"Unsupported report type: {report_type}"
            )

        config = REPORTS[report_type]

        print(
            f"\nDiscovering {report_type.replace('_', ' ')}..."
        )

        report_date = discover_report_date(
            page_text,
            config["date_pattern"]
        )

        download_url = find_report_excel_link(
            soup=soup,
            page_url=PORTAL_URL,
            title_keywords=config["title_keywords"],
            section_keywords=config["section_keywords"]
        )

        validate_download_url(download_url)

        print(f"Report date: {report_date}")
        print("Excel download link discovered.")

        return {
            "report_type": report_type,
            "report_date": report_date,
            "download_url": download_url
        }

    # --------------------------------------------------------
    # 13. DOWNLOAD AND VALIDATE EXCEL WORKBOOK
    # --------------------------------------------------------

    def download_report(self, report_info):

        report_type = report_info["report_type"]
        report_date = report_info["report_date"]
        download_url = report_info["download_url"]

        print(
            f"Downloading {report_type.replace('_', ' ')}..."
        )

        response = self.session.get(
            download_url,
            timeout=120,
            allow_redirects=True
        )

        response.raise_for_status()

        content = response.content

        if not content:

            raise RuntimeError(
                "NPP returned an empty download."
            )

        # Detect old XLS and modern XLSX formats.
        is_xlsx = content.startswith(b"PK\x03\x04")

        is_xls = content.startswith(
            bytes.fromhex("D0CF11E0A1B11AE1")
        )

        if not (is_xlsx or is_xls):

            preview = content[:200].decode(
                "utf-8",
                errors="replace"
            )

            raise RuntimeError(
                "NPP did not return a valid Excel workbook. "
                f"Response begins with: {preview!r}"
            )

        extension = ".xlsx" if is_xlsx else ".xls"

        safe_date = re.sub(
            r"[^A-Za-z0-9-]",
            "-",
            report_date
        )

        filename = (
            f"{REPORTS[report_type]['filename_prefix']}_"
            f"{safe_date}{extension}"
        )

        output_path = RAW_DIR / filename

        file_hash = hashlib.sha256(
            content
        ).hexdigest()

        # Validate workbook before recording provenance.
        try:

            excel_file = pd.ExcelFile(
                BytesIO(content)
            )

            sheet_names = excel_file.sheet_names

            sheet_row_counts = {}

            for sheet_name in sheet_names:

                sheet = pd.read_excel(
                    excel_file,
                    sheet_name=sheet_name
                )

                sheet_row_counts[sheet_name] = int(
                    len(sheet)
                )

            excel_file.close()

        except Exception as error:

            raise RuntimeError(
                "Excel download was received but could not "
                f"be opened: {error}"
            ) from error

        # Avoid recording duplicate downloads.
        history = self.load_history()

        for previous in history:

            if (
                previous.get("sha256") == file_hash
                and previous.get("dataset_id") == report_type
            ):

                print(
                    "This exact workbook is already recorded "
                    "in the NPP ingestion history."
                )

                return previous

        output_path.write_bytes(content)

        metadata = {
            "dataset_id": report_type,
            "title": report_type.replace("_", " ").title(),
            "publisher": (
                "Central Electricity Authority / National Power Portal"
            ),
            "reporting_date": report_date,
            "retrieved_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "source_page": PORTAL_URL,
            "download_url": download_url,
            "local_file": str(
                output_path.relative_to(ROOT)
            ),
            "format": extension.lstrip("."),
            "file_size_bytes": len(content),
            "sha256": file_hash,
            "sheet_names": sheet_names,
            "sheet_row_counts": sheet_row_counts
        }

        history.append(metadata)

        self.save_history(history)

        print(f"Downloaded: {output_path}")
        print(f"Format: {extension}")
        print(f"Workbook sheets: {sheet_names}")

        return metadata

    # --------------------------------------------------------
    # 14. FETCH ONE REPORT
    # --------------------------------------------------------

    def fetch_one(
        self,
        report_type,
        soup,
        page_text
    ):

        report_info = self.discover_report(
            report_type,
            soup,
            page_text
        )

        return self.download_report(
            report_info
        )

    # --------------------------------------------------------
    # 15. FETCH SELECTED REPORTS
    # --------------------------------------------------------

    def fetch_selected(
        self,
        selected_reports
    ):

        soup, page_text = self.get_portal_page()

        results = {}

        for report_type in selected_reports:

            try:

                results[report_type] = self.fetch_one(
                    report_type,
                    soup,
                    page_text
                )

            except (
                requests.RequestException,
                RuntimeError,
                ValueError,
                OSError
            ) as error:

                print(
                    f"\n{report_type} retrieval failed: {error}"
                )

                results[report_type] = {
                    "status": "failed",
                    "error": str(error)
                }

        return results

    # --------------------------------------------------------
    # 16. FETCH ALL CONFIGURED REPORTS
    # --------------------------------------------------------

    def fetch_both(self):

        return self.fetch_selected(
            list(REPORTS.keys())
        )


# ============================================================
# 17. COMMAND-LINE EXECUTION
# ============================================================

def main():

    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "Automatically discover and download "
            "National Power Portal Excel reports."
        )
    )

    parser.add_argument(
        "--report",
        choices=[
            "daily_generation_detail",
            "daily_fuel_generation",
            "monthly_actual_detail",
            "both"
        ],
        default="both"
    )

    parser.add_argument(
        "--discover-only",
        action="store_true",
        help="Discover report URLs without downloading files."
    )

    args = parser.parse_args()

    client = NPPDataClient()

    print("=" * 70)
    print("GRIDPULSE INDIA - AUTOMATIC NPP DATA RETRIEVAL")
    print("=" * 70)

    selected_reports = (
        list(REPORTS.keys())
        if args.report == "both"
        else [args.report]
    )

    soup, page_text = client.get_portal_page()

    successful = 0
    failed = 0

    for report_type in selected_reports:

        try:

            report_info = client.discover_report(
                report_type,
                soup,
                page_text
            )

            if args.discover_only:

                print(
                    f"\n{report_type.upper()}: DISCOVERY SUCCESS"
                )

                print(
                    f"Reporting date: {report_info['report_date']}"
                )

                print(
                    f"URL: {report_info['download_url']}"
                )

                successful += 1

            else:

                result = client.download_report(
                    report_info
                )

                successful += 1

                print(
                    f"\n{report_type.upper()}: SUCCESS"
                )

                print(
                    f"Reporting date: {result['reporting_date']}"
                )

        except (
            requests.RequestException,
            RuntimeError,
            ValueError,
            OSError
        ) as error:

            failed += 1

            print(
                f"\n{report_type.upper()}: FAILED"
            )

            print(error)

    print("\n" + "=" * 70)
    print("NPP RETRIEVAL SUMMARY")
    print("=" * 70)

    if args.discover_only:

        print(
            f"Successful discoveries: {successful}/{len(selected_reports)}"
        )

        print(
            "Discovery-only mode: no files were downloaded."
        )

    else:

        print(
            f"Successful downloads: {successful}/{len(selected_reports)}"
        )

        print(f"Failed reports: {failed}")


if __name__ == "__main__":

    try:
        main()

    except (
        requests.RequestException,
        RuntimeError,
        ValueError,
        OSError
    ) as error:

        print(f"\nNPP CONNECTOR ERROR: {error}")
