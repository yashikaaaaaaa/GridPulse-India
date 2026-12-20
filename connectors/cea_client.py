
from pathlib import Path
from urllib.parse import urljoin
from datetime import datetime, timezone
import hashlib
import json
import re

import requests
from bs4 import BeautifulSoup
import pdfplumber


# ============================================================
# 1. PROJECT PATHS AND OFFICIAL CEA SOURCES
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
CATALOGUE_DIR = PROJECT_ROOT / "data" / "catalogue"

LOG_FILE = CATALOGUE_DIR / "ingestion_log.json"

REPORTS = {
    "energy": {
        "title": "Power Supply Position - Energy",
        "url": (
            "https://cea.nic.in/reports/dashboardView"
            "?headingId=107&lang=en&subHeadingId=1003"
            "&subSubHeadingId=10010"
            "&title=Power+Supply+Position+-+Energy"
        )
    },
    "peak": {
        "title": "Power Supply Position - Peak",
        "url": (
            "https://cea.nic.in/reports/dashboardView"
            "?headingId=107&lang=en&subHeadingId=1003"
            "&subSubHeadingId=10011"
            "&title=Power+Supply+Position+-+Peak"
        )
    }
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 GridPulseIndia/1.0"
}


# ============================================================
# 2. CEA DATA CLIENT
# ============================================================

class CEADataClient:

    def __init__(self):

        self.session = requests.Session()
        self.session.headers.update(HEADERS)

        for folder in [
            RAW_DIR,
            PROCESSED_DIR,
            CATALOGUE_DIR
        ]:
            folder.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------
    # 3. LOAD INGESTION HISTORY
    # --------------------------------------------------------

    def load_history(self):

        if not LOG_FILE.exists():
            return []

        with LOG_FILE.open("r", encoding="utf-8") as file:
            history = json.load(file)

        if not isinstance(history, list):
            raise ValueError("Invalid ingestion history.")

        return history

    # --------------------------------------------------------
    # 4. SAVE INGESTION HISTORY
    # --------------------------------------------------------

    def save_history(self, history):

        with LOG_FILE.open("w", encoding="utf-8") as file:
            json.dump(
                history,
                file,
                indent=4,
                ensure_ascii=False
            )

    # --------------------------------------------------------
    # 5. IDENTIFY REPORTING MONTH
    # --------------------------------------------------------

    @staticmethod
    def parse_report_month(text):

        match = re.search(
            r"\b(20\d{2})[-/](0[1-9]|1[0-2])\b",
            text
        )

        if match:
            return f"{match.group(1)}-{match.group(2)}"

        match = re.search(
            r"\b(20\d{2})[-/](0[1-9]|1[0-2])[-/]\d{2}\b",
            text
        )

        if match:
            return f"{match.group(1)}-{match.group(2)}"

        return None

    # --------------------------------------------------------
    # 6. CONVERT PDF VIEW LINK INTO DOWNLOAD LINK
    # --------------------------------------------------------

    @staticmethod
    def create_download_url(view_url):

        if "/api/dashboardReports/view-pdf/" in view_url:

            return view_url.replace(
                "/api/dashboardReports/view-pdf/",
                "/api/dashboardReports/download-pdf/"
            )

        if "/api/dashboardReports/download-pdf/" in view_url:
            return view_url

        return None

    # --------------------------------------------------------
    # 7. FIND THE LATEST ACTUALLY DOWNLOADABLE PDF
    # --------------------------------------------------------

    def discover_latest_report(self, report_type):

        if report_type not in REPORTS:
            raise ValueError(
                "Choose either energy or peak."
            )

        page_url = REPORTS[report_type]["url"]

        print(
            f"\nChecking CEA {report_type.upper()} archive..."
        )

        response = self.session.get(
            page_url,
            timeout=40
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        available_reports = []

        for row in soup.find_all("tr"):

            row_text = row.get_text(
                " ",
                strip=True
            )

            report_month = self.parse_report_month(
                row_text
            )

            if not report_month:
                continue

            # The CEA page displays a file size when a
            # downloadable report exists.
            has_pdf_file = bool(
                re.search(
                    r"\(\s*[\d.]+\s*KB\s*\)",
                    row_text,
                    re.IGNORECASE
                )
            )

            # Skip entries with no downloadable report.
            # This prevents a report-view page from being
            # mistaken for an actual downloadable file.
            if not has_pdf_file:
                continue

            view_url = None

            for anchor in row.find_all("a", href=True):

                href = urljoin(
                    page_url,
                    anchor["href"]
                )

                if "/api/dashboardReports/view-pdf/" in href:
                    view_url = href
                    break

            if not view_url:
                continue

            download_url = self.create_download_url(
                view_url
            )

            if download_url:

                available_reports.append({
                    "report_month": report_month,
                    "view_url": view_url,
                    "download_url": download_url
                })

        if not available_reports:
            raise RuntimeError(
                "No downloadable CEA PDF reports found. "
                "The archive structure may have changed."
            )

        available_reports.sort(
            key=lambda item: item["report_month"],
            reverse=True
        )

        latest = available_reports[0]

        print(
            f"Latest available PDF: "
            f"{latest['report_month']}"
        )

        return latest

    # --------------------------------------------------------
    # 8. DOWNLOAD AND VALIDATE PDF
    # --------------------------------------------------------

    def download_pdf(
        self,
        report_type,
        report_month,
        download_url
    ):

        print(
            f"Downloading CEA {report_type.upper()} PDF..."
        )

        response = self.session.get(
            download_url,
            timeout=90
        )

        response.raise_for_status()

        content = response.content

        # Verify the actual PDF signature.
        if not content.startswith(b"%PDF-"):

            preview = content[:150].decode(
                "utf-8",
                errors="ignore"
            )

            raise RuntimeError(
                "CEA returned a non-PDF response. "
                f"Response begins with: {preview!r}"
            )

        filename = (
            f"cea_power_supply_{report_type}_"
            f"{report_month}.pdf"
        )

        output_path = RAW_DIR / filename

        output_path.write_bytes(content)

        return output_path, content

    # --------------------------------------------------------
    # 9. EXTRACT TEXT AND TABLES FROM PDF
    # --------------------------------------------------------

    def extract_pdf_data(
        self,
        pdf_path,
        report_type,
        report_month
    ):

        extracted_pages = []
        total_tables = 0

        with pdfplumber.open(pdf_path) as pdf:

            for page_number, page in enumerate(
                pdf.pages,
                start=1
            ):

                page_text = page.extract_text() or ""

                page_tables = page.extract_tables() or []

                total_tables += len(page_tables)

                extracted_pages.append({
                    "page_number": page_number,
                    "text": page_text,
                    "tables": page_tables
                })

        # Save extracted content separately.
        output_file = (
            PROCESSED_DIR
            / f"cea_{report_type}_{report_month}_extracted.json"
        )

        extracted_data = {
            "dataset": REPORTS[report_type]["title"],
            "reporting_month": report_month,
            "publisher": "Central Electricity Authority",
            "source_pdf": pdf_path.name,
            "extracted_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "page_count": len(extracted_pages),
            "table_count": total_tables,
            "pages": extracted_pages
        }

        with output_file.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                extracted_data,
                file,
                indent=4,
                ensure_ascii=False
            )

        return {
            "page_count": len(extracted_pages),
            "table_count": total_tables,
            "extracted_file": str(
                output_file.relative_to(PROJECT_ROOT)
            )
        }

    # --------------------------------------------------------
    # 10. COMPLETE REPORT RETRIEVAL
    # --------------------------------------------------------

    def fetch_report(self, report_type):

        latest = self.discover_latest_report(
            report_type
        )

        pdf_path, content = self.download_pdf(
            report_type=report_type,
            report_month=latest["report_month"],
            download_url=latest["download_url"]
        )

        extraction = self.extract_pdf_data(
            pdf_path=pdf_path,
            report_type=report_type,
            report_month=latest["report_month"]
        )

        metadata = {
            "dataset_id": f"cea_power_supply_{report_type}",
            "title": REPORTS[report_type]["title"],
            "publisher": "Central Electricity Authority, India",
            "reporting_month": latest["report_month"],
            "retrieved_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "source_page": REPORTS[report_type]["url"],
            "download_url": latest["download_url"],
            "local_file": str(
                pdf_path.relative_to(PROJECT_ROOT)
            ),
            "format": "PDF",
            "file_size_bytes": len(content),
            "sha256": hashlib.sha256(
                content
            ).hexdigest(),
            "extraction": extraction
        }

        history = self.load_history()

        history.append(metadata)

        self.save_history(history)

        print(f"PDF saved: {pdf_path}")
        print(
            f"Pages extracted: "
            f"{extraction['page_count']}"
        )
        print(
            f"Tables extracted: "
            f"{extraction['table_count']}"
        )
        print(
            f"Structured extraction: "
            f"{extraction['extracted_file']}"
        )

        return metadata

    # --------------------------------------------------------
    # 11. FETCH ENERGY AND PEAK REPORTS
    # --------------------------------------------------------

    def fetch_both(self):

        results = {}

        for report_type in ["energy", "peak"]:

            try:

                results[report_type] = self.fetch_report(
                    report_type
                )

            except (
                requests.RequestException,
                RuntimeError,
                ValueError,
                OSError
            ) as error:

                print(
                    f"\n{report_type.upper()} retrieval error: "
                    f"{error}"
                )

                results[report_type] = {
                    "status": "failed",
                    "error": str(error)
                }

        return results


# ============================================================
# 12. COMMAND LINE
# ============================================================

def main():

    import argparse

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--report",
        choices=["energy", "peak", "both"],
        default="both"
    )

    args = parser.parse_args()

    client = CEADataClient()

    print("=" * 65)
    print("GRIDPULSE INDIA - CEA AUTOMATIC DATA RETRIEVAL")
    print("=" * 65)

    if args.report == "both":

        results = client.fetch_both()

        print("\nFINAL RETRIEVAL SUMMARY")
        print("-" * 65)

        for name, result in results.items():

            if "local_file" in result:

                print(
                    f"{name.upper()}: SUCCESS "
                    f"({result['reporting_month']})"
                )

            else:

                print(
                    f"{name.upper()}: FAILED "
                    f"({result.get('error')})"
                )

    else:

        result = client.fetch_report(args.report)

        print("\nRETRIEVAL SUCCESSFUL")
        print(f"Reporting month: {result['reporting_month']}")
        print(f"Saved file: {result['local_file']}")


if __name__ == "__main__":

    try:
        main()

    except (
        requests.RequestException,
        RuntimeError,
        ValueError,
        OSError
    ) as error:

        print(f"\nCONNECTOR ERROR: {error}")
