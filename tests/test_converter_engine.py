import json
import os
import sys
import tempfile
import unittest

import fitz
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tools.converter_engine import (
    DEFAULT_TEMPLATE,
    DEFAULT_TEMPLATE_PATH,
    PDFConverterEngine,
    deep_merge,
    load_template,
    main as cli_main,
)


def _create_png_bytes(width, height, color=(40, 120, 200)):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, width, height), False)
    pix.clear_with(0)
    pix.set_rect(pix.irect, color)
    return pix.tobytes("png")


class TestTemplateLoading(unittest.TestCase):
    def test_default_template_loading(self):
        self.assertTrue(os.path.isfile(DEFAULT_TEMPLATE_PATH))
        engine = PDFConverterEngine()

        self.assertEqual(engine.template["name"], "Default Grid Parts Catalog")
        self.assertEqual(engine.template["part_number"]["min_digits"], 7)
        self.assertEqual(engine.template["part_number"]["max_digits"], 12)
        self.assertEqual(len(engine.template["fields"]), 3)
        self.assertEqual(
            [f["name"] for f in engine.template["fields"]],
            ["Name", "Brand", "Package"],
        )
        self.assertEqual(engine.template["excel"]["image_dir_name"], "images")

    def test_deep_merge_partial_override(self):
        partial = {
            "name": "Vendor X Catalog",
            "part_number": {"regex": r"^[A-Z]{2}-\d{4,6}$"},
            "excel": {"sheet_name": "Parts", "row_height": 100},
        }
        merged = deep_merge(DEFAULT_TEMPLATE, partial)

        self.assertEqual(merged["name"], "Vendor X Catalog")
        # Overridden nested keys updated
        self.assertEqual(merged["part_number"]["regex"], r"^[A-Z]{2}-\d{4,6}$")
        self.assertEqual(merged["excel"]["sheet_name"], "Parts")
        self.assertEqual(merged["excel"]["row_height"], 100)
        # Unspecified sibling keys preserved
        self.assertEqual(merged["part_number"]["min_digits"], 7)
        self.assertEqual(merged["excel"]["image_scale"], 0.15)
        self.assertEqual(merged["x_tolerance"], 60)
        # Original DEFAULT_TEMPLATE is not mutated
        self.assertIsNone(DEFAULT_TEMPLATE["part_number"]["regex"])

    def test_partial_custom_template_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tpl_path = os.path.join(tmpdir, "custom.json")
            with open(tpl_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "name": "Partial File Template",
                        "fields": [{"name": "Spec", "dy_min": 10, "dy_max": 50}],
                    },
                    f,
                )

            cfg = load_template(template_path=tpl_path)
            self.assertEqual(cfg["name"], "Partial File Template")
            self.assertEqual(cfg["fields"], [{"name": "Spec", "dy_min": 10, "dy_max": 50}])
            self.assertEqual(cfg["image_x_tolerance"], 100)

    def test_missing_template_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            PDFConverterEngine(template_path="/nonexistent/path/template.json")


class TestPartNumberAndImageFilter(unittest.TestCase):
    def test_default_part_number_rule(self):
        engine = PDFConverterEngine()
        self.assertTrue(engine.is_part_number("1234567"))
        self.assertTrue(engine.is_part_number("123456789012"))
        self.assertTrue(engine.is_part_number("123-456-789"))
        self.assertFalse(engine.is_part_number("123456"))
        self.assertFalse(engine.is_part_number("1234567890123"))
        self.assertFalse(engine.is_part_number("ABCDEFG"))
        self.assertFalse(engine.is_part_number(""))

    def test_clean_non_digits_disabled(self):
        engine = PDFConverterEngine(
            template_config={"part_number": {"clean_non_digits": False}}
        )
        self.assertTrue(engine.is_part_number("12345678"))
        self.assertFalse(engine.is_part_number("123-456-78"))

    def test_custom_regex_part_number(self):
        engine = PDFConverterEngine(
            template_config={"part_number": {"regex": r"^[A-Z]{2}-\d{4,6}$"}}
        )
        self.assertTrue(engine.is_part_number("AB-1234"))
        self.assertTrue(engine.is_part_number("XY-987654"))
        self.assertFalse(engine.is_part_number("12345678"))
        self.assertFalse(engine.is_part_number("A-1234"))
        self.assertFalse(engine.is_part_number("AB-123"))

    def test_image_filter_rules(self):
        engine = PDFConverterEngine()
        # Typical 80x80 product photo on a 600x800 page
        self.assertTrue(engine.is_valid_image(80, 80, 600, 800))
        # Too large area (> 40% of page)
        self.assertFalse(engine.is_valid_image(500, 500, 600, 800))
        # Full-width banner (> 90% width)
        self.assertFalse(engine.is_valid_image(560, 40, 600, 800))
        # Tiny decoration (< 10px)
        self.assertFalse(engine.is_valid_image(8, 50, 600, 800))
        # Extreme aspect ratio (> 5.0)
        self.assertFalse(engine.is_valid_image(120, 15, 600, 800))


class TestSyntheticPDFExtraction(unittest.TestCase):
    def _build_default_catalog_pdf(self, pdf_path):
        doc = fitz.open()
        page = doc.new_page(width=600, height=800)

        # Insert an oversized background image (should be filtered out)
        bg_png = _create_png_bytes(40, 40, color=(240, 240, 240))
        page.insert_image(fitz.Rect(0, 0, 580, 780), stream=bg_png)

        # Insert a valid product photo above the part number
        product_png = _create_png_bytes(60, 60, color=(30, 140, 220))
        page.insert_image(fitz.Rect(90, 90, 170, 170), stream=product_png)

        # Anchor part number around center y ~= 200
        page.insert_text((100, 205), "P/N", fontsize=11)
        page.insert_text((100, 205), "   10023456", fontsize=11)
        # Name field: dy ~ 35 (within 15..55)
        page.insert_text((100, 240), "Name Resistor", fontsize=11)
        # Brand field: dy ~ 70 (within 55..85)
        page.insert_text((100, 275), "Brand AcmeCorp", fontsize=11)
        # Package field: dy ~ 105 (within 85..130)
        page.insert_text((100, 310), "Package SMD0805", fontsize=11)
        # Excluded keyword nearby
        page.insert_text((100, 255), "ISO9001", fontsize=11)

        doc.save(pdf_path)
        doc.close()

    def test_end_to_end_default_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "sample_catalog.pdf")
            output_xlsx = os.path.join(tmpdir, "out.xlsx")
            self._build_default_catalog_pdf(pdf_path)

            logs = []
            progress = []
            engine = PDFConverterEngine(
                progress_callback=progress.append,
                log_callback=logs.append,
            )
            extracted = engine.convert([pdf_path], output_xlsx)

            self.assertEqual(len(extracted), 1)
            item = extracted[0]
            self.assertEqual(item["P/N"], "10023456")
            self.assertEqual(item["Name"], "Resistor")
            self.assertEqual(item["Brand"], "AcmeCorp")
            self.assertEqual(item["Package"], "SMD0805")
            self.assertTrue(item["Image_Path"].startswith("images" + os.sep))

            saved_img = os.path.join(tmpdir, item["Image_Path"])
            self.assertTrue(os.path.isfile(saved_img))
            self.assertTrue(os.path.isfile(output_xlsx))
            self.assertEqual(progress[-1], 100)

            df = pd.read_excel(output_xlsx, sheet_name="Sheet1")
            self.assertEqual(
                list(df.columns),
                ["P/N", "Name", "Brand", "Package", "Image_Path", "Product Image"],
            )
            self.assertEqual(len(df), 1)
            self.assertEqual(str(df.iloc[0]["P/N"]), "10023456")
            self.assertEqual(df.iloc[0]["Name"], "Resistor")

    def test_end_to_end_custom_regex_and_dynamic_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "vendor_catalog.pdf")
            output_xlsx = os.path.join(tmpdir, "vendor.xlsx")

            doc = fitz.open()
            page = doc.new_page(width=600, height=800)
            page.insert_text((120, 200), "AB-45678", fontsize=11)
            page.insert_text((120, 230), "Desc Capacitor", fontsize=11)
            page.insert_text((120, 265), "Voltage 50V", fontsize=11)
            doc.save(pdf_path)
            doc.close()

            custom_config = {
                "name": "Custom Vendor Template",
                "part_number": {"regex": r"^[A-Z]{2}-\d{4,6}$"},
                "strip_labels": ["Desc", "Voltage"],
                "fields": [
                    {"name": "Description", "dy_min": 15, "dy_max": 48},
                    {"name": "Rating", "dy_min": 48, "dy_max": 90},
                ],
                "excel": {
                    "sheet_name": "Catalog",
                    "image_dir_name": "part_imgs",
                    "image_scale": 0.2,
                    "row_height": 90,
                },
            }

            engine = PDFConverterEngine(template_config=custom_config, log_callback=lambda _: None)
            extracted = engine.convert([pdf_path], output_xlsx)

            self.assertEqual(len(extracted), 1)
            self.assertEqual(extracted[0]["P/N"], "AB-45678")
            self.assertEqual(extracted[0]["Description"], "Capacitor")
            self.assertEqual(extracted[0]["Rating"], "50V")

            df = pd.read_excel(output_xlsx, sheet_name="Catalog")
            self.assertEqual(
                list(df.columns),
                ["P/N", "Description", "Rating", "Image_Path", "Product Image"],
            )
            self.assertEqual(df.iloc[0]["Description"], "Capacitor")
            self.assertEqual(df.iloc[0]["Rating"], "50V")

    def test_edge_cases_blank_pdf_and_cwd_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Blank PDF (no part numbers)
            blank_pdf = os.path.join(tmpdir, "blank.pdf")
            doc = fitz.open()
            doc.new_page(width=400, height=400)
            doc.save(blank_pdf)
            doc.close()

            # Valid PDF saved with bare relative filename in tmpdir
            sample_pdf = os.path.join(tmpdir, "sample.pdf")
            self._build_default_catalog_pdf(sample_pdf)

            old_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)
                engine = PDFConverterEngine(log_callback=lambda _: None)
                self.assertEqual(engine.convert([blank_pdf], "empty.xlsx"), [])

                rc = cli_main(
                    [sample_pdf, "-o", "cli_output.xlsx", "--template", DEFAULT_TEMPLATE_PATH]
                )
                self.assertEqual(rc, 0)
                self.assertTrue(os.path.isfile(os.path.join(tmpdir, "cli_output.xlsx")))
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
