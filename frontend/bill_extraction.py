"""Local electricity-bill text extraction and field validation."""
from __future__ import annotations

import io
import os
import re
import shutil
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import mean
from typing import Any


BILL_FIELD_GROUPS = {
    "Provider and consumer": (
        "provider",
        "consumer_number",
        "consumer_name",
    ),
    "Billing period and meter": (
        "billing_period",
        "bill_date",
        "previous_reading",
        "current_reading",
        "units_consumed",
        "due_date",
    ),
    "Charges and adjustments": (
        "fixed_charges",
        "energy_charges",
        "other_charges",
        "subsidy",
        "adjustments",
        "total_payable",
    ),
}

BILL_FIELD_LABELS = {
    "provider": "Electricity provider",
    "consumer_number": "Consumer number",
    "consumer_name": "Consumer name",
    "billing_period": "Billing period",
    "bill_date": "Bill date",
    "previous_reading": "Previous meter reading",
    "current_reading": "Current meter reading",
    "units_consumed": "Units consumed (kWh)",
    "fixed_charges": "Fixed charges",
    "energy_charges": "Energy charges",
    "other_charges": "Other charges",
    "subsidy": "Subsidy",
    "adjustments": "Adjustments",
    "total_payable": "Total payable amount",
    "due_date": "Due date",
}

_FIELD_ALIASES = {
    "provider": (
        "electricity provider",
        "electricity supplier",
        "service provider",
        "distribution licensee",
        "distribution company",
        "discom",
        "utility provider",
        "provider",
        "supplier",
    ),
    "consumer_number": (
        "consumer number",
        "consumer no",
        "customer number",
        "customer no",
        "account number",
        "account no",
        "service connection number",
        "service connection no",
        "connection number",
        "ca number",
        "ca no",
        "rr number",
        "rr no",
        "consumer id",
        "customer id",
    ),
    "consumer_name": (
        "consumer name",
        "customer name",
        "name of consumer",
        "name of customer",
    ),
    "billing_period": (
        "billing period",
        "bill period",
        "consumption period",
        "period of billing",
        "reading period",
    ),
    "bill_date": (
        "bill date",
        "date of bill",
        "date of issue",
        "issue date",
        "invoice date",
    ),
    "previous_reading": (
        "previous meter reading",
        "previous reading",
        "old meter reading",
        "old reading",
        "last meter reading",
        "last reading",
    ),
    "current_reading": (
        "current meter reading",
        "present meter reading",
        "current reading",
        "present reading",
        "latest meter reading",
    ),
    "units_consumed": (
        "total units consumed",
        "units billed",
        "billed units",
        "units consumed",
        "consumed units",
        "energy consumed",
        "consumption units",
        "units used",
        "consumption",
    ),
    "fixed_charges": (
        "fixed charges",
        "fixed charge",
        "customer charges",
        "service charges",
    ),
    "energy_charges": (
        "energy charges",
        "energy charge",
        "electricity charges",
        "electricity charge",
        "energy cost",
    ),
    "other_charges": (
        "other charges",
        "other charge",
        "additional charges",
        "additional charge",
        "electricity duty",
        "meter rent",
        "taxes",
        "tax",
        "miscellaneous charges",
        "miscellaneous charge",
    ),
    "subsidy": (
        "subsidy",
        "government subsidy",
        "bill subsidy",
    ),
    "adjustments": (
        "adjustments",
        "adjustment",
        "arrears adjustment",
        "credit adjustment",
    ),
    "total_payable": (
        "total amount payable",
        "total payable amount",
        "total payable",
        "net payable amount",
        "net payable",
        "amount payable",
        "amount due",
        "total bill amount",
        "bill amount",
    ),
    "due_date": (
        "payment due date",
        "due date",
        "pay by",
        "last date for payment",
    ),
}
_ALL_FIELD_LABELS = tuple(
    sorted(
        {alias for aliases in _FIELD_ALIASES.values() for alias in aliases},
        key=len,
        reverse=True,
    )
)
_FIELD_LABEL_START_PATTERN = re.compile(
    r"^\s*(?:"
    + "|".join(re.escape(label) for label in _ALL_FIELD_LABELS)
    + r")(?=\b|[:#=\-\s]|$)",
    re.IGNORECASE,
)
_FIELD_LABEL_BOUNDARY_PATTERN = re.compile(
    r"\s+(?:"
    + "|".join(re.escape(label) for label in _ALL_FIELD_LABELS)
    + r")(?=\b|[:#=\-\s]|$)",
    re.IGNORECASE,
)

_DATE_PATTERN = re.compile(
    r"\b(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|\d{1,2}[- ]+[A-Za-z]{3,9}[- ]+\d{2,4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}"
    r")\b"
)
_NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])[-+]?\s*\d[\d,]*(?:\.\d+)?")


def _has_meaningful_text(text: str) -> bool:
    words = re.findall(r"[A-Za-z0-9]+", text)
    return len(words) >= 4 and sum(map(len, words)) >= 16


def _resolve_tesseract():
    try:
        import pytesseract
    except ImportError as error:
        raise RuntimeError(
            "Local OCR requires pytesseract. Install the project requirements "
            "and the Tesseract OCR application."
        ) from error

    configured_command = os.getenv("TESSERACT_CMD", "").strip()
    if configured_command:
        command_path = Path(configured_command).expanduser()
        if not command_path.is_file():
            raise RuntimeError(
                "TESSERACT_CMD does not point to a Tesseract executable. "
                "Install Tesseract locally or correct TESSERACT_CMD."
            )
        pytesseract.pytesseract.tesseract_cmd = str(command_path)
    elif shutil.which("tesseract") is None:
        raise RuntimeError(
            "This document needs OCR, but the local Tesseract executable was "
            "not found. Install Tesseract OCR and add it to PATH, or set "
            "TESSERACT_CMD. GridPulse does not send documents to a cloud OCR service."
        )
    return pytesseract


def _ocr_image(image) -> tuple[str, float | None]:
    from PIL import ImageEnhance, ImageOps

    pytesseract = _resolve_tesseract()
    prepared = ImageOps.autocontrast(ImageOps.grayscale(image))
    if prepared.width < 1600:
        scale = min(2, 1600 / max(prepared.width, 1))
        prepared = prepared.resize(
            (int(prepared.width * scale), int(prepared.height * scale))
        )
    prepared = ImageEnhance.Contrast(prepared).enhance(1.15)

    try:
        data = pytesseract.image_to_data(
            prepared,
            lang="eng",
            config="--psm 6",
            output_type=pytesseract.Output.DICT,
        )
    except pytesseract.TesseractNotFoundError as error:
        raise RuntimeError(
            "The local Tesseract executable could not be started. Check PATH "
            "or set TESSERACT_CMD to its full path."
        ) from error
    except pytesseract.TesseractError as error:
        raise RuntimeError(f"Local Tesseract OCR failed: {error}") from error
    finally:
        prepared.close()

    line_words: dict[tuple[Any, ...], list[str]] = {}
    confidence_values = []
    count = len(data.get("text", []))
    for index in range(count):
        word = str(data["text"][index]).strip()
        if not word:
            continue
        line_key = tuple(
            data.get(name, [0] * count)[index]
            for name in ("block_num", "par_num", "line_num")
        )
        line_words.setdefault(line_key, []).append(word)
        try:
            confidence = float(data.get("conf", ["-1"] * count)[index])
        except (TypeError, ValueError):
            continue
        if 0 <= confidence <= 100:
            confidence_values.append(confidence)

    extracted_text = "\n".join(
        " ".join(words) for words in line_words.values()
    ).strip()
    average_confidence = (
        round(mean(confidence_values), 1) if confidence_values else None
    )
    return extracted_text, average_confidence


def _render_pdf_page(document, page_number: int):
    page = document[page_number]
    bitmap = None
    try:
        bitmap = page.render(scale=2.0)
        return bitmap.to_pil()
    finally:
        if bitmap is not None:
            bitmap.close()
        page.close()


def _extract_pdf_text(content: bytes) -> dict:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content), strict=False)
    except PdfReadError as error:
        raise RuntimeError(
            "This PDF could not be read. It may be damaged or use an "
            "unsupported PDF format."
        ) from error
    if reader.is_encrypted:
        raise RuntimeError(
            "This PDF is password-protected. Upload an unlocked copy of the bill."
        )
    if not reader.pages:
        raise RuntimeError("This PDF contains no pages.")

    page_texts = []
    ocr_page_numbers = []
    for page_number, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        page_texts.append(text)
        if not _has_meaningful_text(text):
            ocr_page_numbers.append(page_number)
    selectable_text_used = len(ocr_page_numbers) < len(page_texts)

    ocr_confidences = []
    if ocr_page_numbers:
        try:
            import pypdfium2
        except ImportError as error:
            raise RuntimeError(
                "Scanned PDF pages need local PDF rendering. Install the "
                "project requirements, including pypdfium2."
            ) from error

        try:
            document = pypdfium2.PdfDocument(content)
        except Exception as error:
            raise RuntimeError(
                "Scanned PDF pages could not be rendered for local OCR."
            ) from error

        try:
            for page_number in ocr_page_numbers:
                try:
                    image = _render_pdf_page(document, page_number)
                    try:
                        page_text, confidence = _ocr_image(image)
                    finally:
                        image.close()
                except RuntimeError:
                    raise
                except Exception as error:
                    raise RuntimeError(
                        f"PDF page {page_number + 1} could not be rendered "
                        "for local OCR."
                    ) from error
                page_texts[page_number] = page_text
                if confidence is not None:
                    ocr_confidences.append(confidence)
        finally:
            document.close()

    combined_text = "\n\n".join(text.strip() for text in page_texts).strip()
    return {
        "text": combined_text,
        "page_count": len(page_texts),
        "ocr_used": bool(ocr_page_numbers),
        "ocr_pages": [number + 1 for number in ocr_page_numbers],
        "selectable_text_used": selectable_text_used,
        "ocr_confidence": (
            round(mean(ocr_confidences), 1) if ocr_confidences else None
        ),
    }


def _extract_image_text(content: bytes) -> dict:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(content)) as opened_image:
            image = ImageOps.exif_transpose(opened_image).convert("RGB")
            image.load()
    except (UnidentifiedImageError, OSError) as error:
        raise RuntimeError(
            "This image could not be opened. Upload a readable JPG, JPEG, or PNG."
        ) from error

    try:
        text, confidence = _ocr_image(image)
    finally:
        image.close()

    return {
        "text": text,
        "page_count": 1,
        "ocr_used": True,
        "ocr_pages": [1],
        "ocr_confidence": confidence,
    }


def _find_labeled_value(text: str, aliases: tuple[str, ...]) -> str | None:
    labels = "|".join(
        re.escape(alias)
        for alias in sorted(aliases, key=len, reverse=True)
    )
    pattern = re.compile(
        rf"(?<!\w)(?:{labels})(?!\w)\s*[:#=\-]?\s*(.*)$",
        re.IGNORECASE,
    )
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = pattern.search(line)
        if not match:
            continue
        value = match.group(1).strip()
        if not value and index + 1 < len(lines):
            next_line = lines[index + 1].strip()
            if not _FIELD_LABEL_START_PATTERN.match(next_line):
                value = next_line
        if value:
            boundary = _FIELD_LABEL_BOUNDARY_PATTERN.search(value)
            return value[: boundary.start()].strip() if boundary else value
    return None


def _extract_number(value: str | None) -> str | None:
    if not value:
        return None
    match = _NUMBER_PATTERN.search(value.replace("−", "-"))
    if not match:
        return None
    return re.sub(r"\s+", "", match.group(0))


def _extract_identifier(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(r"\b[A-Z0-9][A-Z0-9/-]{2,30}\b", value, re.IGNORECASE)
    if not match or not any(character.isdigit() for character in match.group(0)):
        return None
    return match.group(0)


def _extract_date(value: str | None) -> str | None:
    if not value:
        return None
    match = _DATE_PATTERN.search(value)
    return match.group(0) if match else None


def extract_bill_fields(text: str) -> dict[str, str | None]:
    """Extract only values associated with recognized bill labels."""
    fields: dict[str, str | None] = {}
    for field, aliases in _FIELD_ALIASES.items():
        value = _find_labeled_value(text, aliases)
        if field == "consumer_number":
            value = _extract_identifier(value)
        elif field in {
            "previous_reading",
            "current_reading",
            "units_consumed",
            "fixed_charges",
            "energy_charges",
            "other_charges",
            "subsidy",
            "adjustments",
            "total_payable",
        }:
            value = _extract_number(value)
        elif field in {"bill_date", "due_date"}:
            value = _extract_date(value)
        elif field == "billing_period" and value:
            dates = _DATE_PATTERN.findall(value)
            if len(dates) >= 2:
                value = f"{dates[0]} - {dates[1]}"
        elif value:
            value = re.sub(r"\s{2,}", " ", value).strip(" \t:=-")
        fields[field] = value or None
    return fields


def _decimal_value(value: str) -> Decimal | None:
    if not value:
        return None
    cleaned = re.sub(r"(?i)\b(?:inr|rs\.?)\b", "", value)
    cleaned = cleaned.replace(",", "").replace("₹", "").strip()
    match = re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _is_valid_date(value: str) -> bool:
    for date_text in _DATE_PATTERN.findall(value):
        for date_format in (
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d/%m/%Y",
            "%d/%m/%y",
            "%d-%m-%Y",
            "%d-%m-%y",
            "%d.%m.%Y",
            "%d %B %Y",
            "%d %b %Y",
            "%d-%B-%Y",
            "%d-%b-%Y",
            "%d-%b-%y",
            "%B %d %Y",
            "%b %d %Y",
            "%B %d, %Y",
            "%b %d, %Y",
        ):
            try:
                datetime.strptime(date_text, date_format)
                return True
            except ValueError:
                continue
    return False


def validate_bill_fields(fields: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Validate user-reviewed values without filling or estimating missing data."""
    errors = {}
    warnings = []
    numeric_fields = (
        "previous_reading",
        "current_reading",
        "units_consumed",
        "fixed_charges",
        "energy_charges",
        "other_charges",
        "subsidy",
        "adjustments",
        "total_payable",
    )
    for field in numeric_fields:
        value = fields.get(field, "").strip()
        if not value:
            continue
        number = _decimal_value(value)
        if number is None:
            errors[field] = "Enter a number using digits and an optional decimal point."
        elif number < 0 and field not in {"subsidy", "adjustments"}:
            errors[field] = "This value cannot be negative."

    for field in ("bill_date", "due_date"):
        value = fields.get(field, "").strip()
        if value and not _is_valid_date(value):
            errors[field] = "Enter a recognizable date, for example DD/MM/YYYY."

    previous = _decimal_value(fields.get("previous_reading", ""))
    current = _decimal_value(fields.get("current_reading", ""))
    if previous is not None and current is not None and current < previous:
        warnings.append(
            "The current meter reading is lower than the previous reading. "
            "Check for meter rollover or an extraction error."
        )
    return errors, warnings


def extract_electricity_bill(content: bytes, filename: str) -> dict:
    """Extract text from a bill using selectable text first, then local OCR."""
    suffix = Path(filename).suffix.casefold()
    if suffix == ".pdf":
        extracted = _extract_pdf_text(content)
        source_type = (
            "PDF text + local OCR"
            if extracted["ocr_used"] and extracted["selectable_text_used"]
            else "PDF local OCR"
            if extracted["ocr_used"]
            else "PDF selectable text"
        )
    elif suffix in {".jpg", ".jpeg", ".png"}:
        extracted = _extract_image_text(content)
        source_type = "Image local OCR"
    else:
        raise ValueError("Upload a PDF, JPG, JPEG, or PNG electricity bill.")

    if not extracted["text"].strip():
        raise RuntimeError(
            "No readable text was detected. Upload a clearer bill image or "
            "a higher-resolution scan."
        )
    extracted["fields"] = extract_bill_fields(extracted["text"])
    extracted["source_type"] = source_type
    return extracted
