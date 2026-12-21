import io
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from frontend.bill_extraction import extract_electricity_bill


ROOT = Path(__file__).resolve().parents[1]
ENERGY_PDF = ROOT / "data" / "raw" / "cea_power_supply_energy_2026-10.pdf"
PEAK_PDF = ROOT / "data" / "raw" / "cea_power_supply_peak_2026-10.pdf"


def merge_pdf_pages(*contents):
    writer = PdfWriter()
    for content in contents:
        reader = PdfReader(io.BytesIO(content))
        for page in reader.pages:
            writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def render_source_page_as_image_pdf(content):
    import pypdfium2

    document = pypdfium2.PdfDocument(content)
    try:
        page = document[0]
        try:
            bitmap = page.render(scale=1.5)
            try:
                image = bitmap.to_pil()
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        document.close()
    output = io.BytesIO()
    image.save(output, format="PDF")
    image.close()
    return output.getvalue()


class BillExtractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.energy_content = ENERGY_PDF.read_bytes()
        cls.peak_content = PEAK_PDF.read_bytes()
        cls.source_text = PdfReader(io.BytesIO(cls.energy_content)).pages[0].extract_text()

    def test_selectable_text_pdf_is_extracted_without_ocr(self):
        result = extract_electricity_bill(
            self.energy_content,
            "cea_power_supply_energy_2026-10.pdf",
        )

        self.assertEqual(result["page_count"], 1)
        self.assertFalse(result["ocr_used"])
        self.assertEqual(result["source_type"], "PDF selectable text")
        self.assertIn(self.source_text[:40], result["text"])
        self.assertTrue(all(value is None for value in result["fields"].values()))

    def test_multi_page_pdf_extracts_all_selectable_pages(self):
        multi_page = merge_pdf_pages(self.energy_content, self.peak_content)

        result = extract_electricity_bill(multi_page, "combined_reports.pdf")

        self.assertEqual(result["page_count"], 2)
        self.assertFalse(result["ocr_used"])
        self.assertIn(self.source_text[:40], result["text"])
        self.assertIn(
            PdfReader(io.BytesIO(self.peak_content)).pages[0].extract_text()[:40],
            result["text"],
        )

    def test_mixed_pdf_uses_text_for_selectable_pages_and_ocr_for_scanned_pages(self):
        scanned_page = render_source_page_as_image_pdf(self.peak_content)
        mixed_pdf = merge_pdf_pages(self.energy_content, scanned_page)
        ocr_text = PdfReader(io.BytesIO(self.peak_content)).pages[0].extract_text()

        with patch(
            "frontend.bill_extraction._ocr_image",
            return_value=(ocr_text, 82.0),
        ) as ocr:
            result = extract_electricity_bill(mixed_pdf, "mixed_report.pdf")

        self.assertEqual(result["page_count"], 2)
        self.assertTrue(result["ocr_used"])
        self.assertEqual(result["ocr_pages"], [2])
        self.assertEqual(result["ocr_confidence"], 82.0)
        self.assertEqual(result["source_type"], "PDF text + local OCR")
        self.assertEqual(ocr.call_count, 1)
        self.assertIn(ocr_text[:40], result["text"])

    def test_scanned_pdf_uses_ocr_without_claiming_selectable_text(self):
        scanned_page = render_source_page_as_image_pdf(self.energy_content)
        with patch(
            "frontend.bill_extraction._ocr_image",
            return_value=(self.source_text, 82.0),
        ):
            result = extract_electricity_bill(scanned_page, "scanned_report.pdf")

        self.assertTrue(result["ocr_used"])
        self.assertEqual(result["source_type"], "PDF local OCR")

    def test_jpg_and_png_uploads_are_sent_to_local_ocr(self):
        import pypdfium2

        document = pypdfium2.PdfDocument(self.energy_content)
        try:
            page = document[0]
            try:
                bitmap = page.render(scale=1.5)
                try:
                    source_image = bitmap.to_pil()
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            document.close()

        try:
            for extension, image_format in ((".jpg", "JPEG"), (".png", "PNG")):
                with self.subTest(extension=extension):
                    image_bytes = io.BytesIO()
                    source_image.save(image_bytes, format=image_format)
                    with patch(
                        "frontend.bill_extraction._ocr_image",
                        return_value=(self.source_text, 88.0),
                    ) as ocr:
                        result = extract_electricity_bill(
                            image_bytes.getvalue(),
                            f"source_page{extension}",
                        )
                    self.assertTrue(result["ocr_used"])
                    self.assertEqual(result["source_type"], "Image local OCR")
                    self.assertEqual(result["ocr_confidence"], 88.0)
                    ocr.assert_called_once()
        finally:
            source_image.close()

    def test_password_protected_pdf_has_a_clear_error(self):
        writer = PdfWriter()
        reader = PdfReader(io.BytesIO(self.energy_content))
        writer.add_page(reader.pages[0])
        writer.encrypt("local-test-password")
        protected = io.BytesIO()
        writer.write(protected)

        with self.assertRaisesRegex(RuntimeError, "password-protected"):
            extract_electricity_bill(protected.getvalue(), "protected.pdf")

    def test_unreadable_pdf_has_a_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "could not be read"):
            extract_electricity_bill(b"not a PDF", "unreadable.pdf")

    def test_scanned_pdf_reports_missing_local_tesseract(self):
        scanned_page = render_source_page_as_image_pdf(self.energy_content)
        with patch(
            "frontend.bill_extraction._resolve_tesseract",
            side_effect=RuntimeError("local Tesseract is unavailable"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "local Tesseract is unavailable",
            ):
                extract_electricity_bill(scanned_page, "scanned.pdf")


if __name__ == "__main__":
    unittest.main()
