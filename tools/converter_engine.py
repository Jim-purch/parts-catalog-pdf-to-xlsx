import argparse
import copy
import json
import os
import re
import sys

import fitz
import pandas as pd


DEFAULT_TEMPLATE = {
    "name": "Default Grid Parts Catalog",
    "part_number": {
        "regex": None,
        "clean_non_digits": True,
        "min_digits": 7,
        "max_digits": 12,
    },
    "exclude_keywords": ["P/N", "ISO"],
    "strip_labels": ["Name", "Brand", "Package"],
    "x_tolerance": 60,
    "image_x_tolerance": 100,
    "image_filter": {
        "max_area_ratio": 0.4,
        "max_width_ratio": 0.9,
        "max_height_ratio": 0.9,
        "min_dimension": 10,
        "min_aspect_ratio": 0.2,
        "max_aspect_ratio": 5.0,
    },
    "fields": [
        {"name": "Name", "dy_min": 15, "dy_max": 55},
        {"name": "Brand", "dy_min": 55, "dy_max": 85},
        {"name": "Package", "dy_min": 85, "dy_max": 130},
    ],
    "excel": {
        "sheet_name": "Sheet1",
        "image_dir_name": "images",
        "image_scale": 0.15,
        "row_height": 80,
    },
}

DEFAULT_TEMPLATE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "templates",
    "default_catalog.json",
)


def deep_merge(base, override):
    """Return a new dict merging override into base recursively.

    Nested dicts are merged key-by-key; lists and scalar values in override
    replace the corresponding values in base.
    """
    result = copy.deepcopy(base)
    if not isinstance(override, dict):
        return result

    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_template(template_path=None, template_config=None):
    """Load and merge template configuration.

    Resolution order (later overrides earlier):
    1. Built-in DEFAULT_TEMPLATE
    2. templates/default_catalog.json (when template_path is not given and file exists)
    3. JSON file at template_path (if provided)
    4. template_config dict (if provided)
    """
    config = copy.deepcopy(DEFAULT_TEMPLATE)

    if template_path:
        with open(template_path, "r", encoding="utf-8") as f:
            file_config = json.load(f)
        if not isinstance(file_config, dict):
            raise ValueError(f"Template JSON must be an object: {template_path}")
        config = deep_merge(config, file_config)
    elif os.path.isfile(DEFAULT_TEMPLATE_PATH):
        with open(DEFAULT_TEMPLATE_PATH, "r", encoding="utf-8") as f:
            default_file_config = json.load(f)
        if isinstance(default_file_config, dict):
            config = deep_merge(config, default_file_config)

    if template_config is not None:
        if not isinstance(template_config, dict):
            raise ValueError("template_config must be a dict")
        config = deep_merge(config, template_config)

    return config


class PDFConverterEngine:
    def __init__(
        self,
        progress_callback=None,
        log_callback=None,
        template_path=None,
        template_config=None,
    ):
        self.progress_callback = progress_callback
        self.log_callback = log_callback
        self.template_path = template_path
        self.template = load_template(
            template_path=template_path,
            template_config=template_config,
        )

        pn_regex = self.template.get("part_number", {}).get("regex")
        self._pn_regex = re.compile(pn_regex) if pn_regex else None

    def log(self, message):
        if self.log_callback:
            self.log_callback(message)
        else:
            print(message)

    def set_progress(self, value):
        if self.progress_callback:
            self.progress_callback(value)

    def is_part_number(self, text):
        if not text:
            return False

        pn_cfg = self.template.get("part_number", {})
        if self._pn_regex is not None:
            return bool(self._pn_regex.search(text.strip()))

        if pn_cfg.get("clean_non_digits", True):
            clean = re.sub(r"[^0-9]", "", text)
        else:
            clean = text.strip()
            if not clean.isdigit():
                return False

        min_digits = pn_cfg.get("min_digits", 7)
        max_digits = pn_cfg.get("max_digits", 12)
        return min_digits <= len(clean) <= max_digits

    def is_valid_image(self, img_width, img_height, page_width, page_height):
        """Filter out background images, full-page banners, and thin decorations."""
        img_filter = self.template.get("image_filter", {})
        page_area = page_width * page_height
        img_area = img_width * img_height

        # 1. Skip if image is too large (likely a background)
        max_area_ratio = img_filter.get("max_area_ratio", 0.4)
        if page_area > 0 and img_area > page_area * max_area_ratio:
            return False

        # 2. Skip if image covers almost full width or height
        max_width_ratio = img_filter.get("max_width_ratio", 0.9)
        max_height_ratio = img_filter.get("max_height_ratio", 0.9)
        if (
            (page_width > 0 and img_width > page_width * max_width_ratio)
            or (page_height > 0 and img_height > page_height * max_height_ratio)
        ):
            return False

        # 3. Skip if image is extremely thin or short (decoration lines/borders)
        min_dimension = img_filter.get("min_dimension", 10)
        if img_width < min_dimension or img_height < min_dimension:
            return False

        # 4. Skip if aspect ratio is too extreme (not a typical product photo)
        aspect_ratio = img_width / img_height if img_height != 0 else 0
        min_aspect_ratio = img_filter.get("min_aspect_ratio", 0.2)
        max_aspect_ratio = img_filter.get("max_aspect_ratio", 5.0)
        if aspect_ratio > max_aspect_ratio or aspect_ratio < min_aspect_ratio:
            return False

        return True

    def _clean_field_value(self, value):
        strip_labels = self.template.get("strip_labels", [])
        cleaned = value
        for label in strip_labels:
            if label:
                cleaned = cleaned.replace(label, "")
        return re.sub(r"\s+", " ", cleaned).strip()

    def extract_from_pdf(self, pdf_path, image_output_dir):
        results = []
        doc = fitz.open(pdf_path)
        pdf_name = os.path.basename(pdf_path)
        total_pages = len(doc)

        if total_pages == 0:
            doc.close()
            return results

        fields = self.template.get("fields", [])
        field_names = [f["name"] for f in fields]
        exclude_keywords = self.template.get("exclude_keywords", [])
        x_tolerance = self.template.get("x_tolerance", 60)
        image_x_tolerance = self.template.get("image_x_tolerance", 100)

        for page_num in range(total_pages):
            self.set_progress((page_num / total_pages) * 50)  # First 50% for extraction
            page = doc[page_num]
            words = page.get_text("words")

            anchors = []
            for w in words:
                text = w[4]
                if self.is_part_number(text):
                    anchors.append(
                        {
                            "text": text,
                            "bbox": w[:4],
                            "center": ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2),
                        }
                    )

            page_images = []
            page_rect = page.rect

            for img_info in page.get_images(full=True):
                xref = img_info[0]
                rects = page.get_image_rects(xref)
                if rects:
                    rect = rects[0]
                    if not self.is_valid_image(
                        rect.width, rect.height, page_rect.width, page_rect.height
                    ):
                        continue

                    page_images.append(
                        {
                            "xref": xref,
                            "rect": rect,
                            "center": ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2),
                        }
                    )

            for anchor in anchors:
                pn = anchor["text"]
                ax, ay = anchor["center"]

                item = {"P/N": pn}
                for name in field_names:
                    item[name] = ""
                item["Image_Path"] = ""

                for w in words:
                    wx, wy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
                    if abs(wx - ax) < x_tolerance:
                        dy = wy - ay
                        text = w[4]

                        if text == pn or self.is_part_number(text):
                            continue
                        if any(k in text for k in exclude_keywords):
                            continue

                        for field in fields:
                            if field["dy_min"] <= dy < field["dy_max"]:
                                name = field["name"]
                                item[name] = (item[name] + " " + text).strip()
                                break

                if page_images:
                    relevant_imgs = [
                        img
                        for img in page_images
                        if img["center"][1] < ay
                        and abs(img["center"][0] - ax) < image_x_tolerance
                    ]
                    if relevant_imgs:
                        best_img = min(relevant_imgs, key=lambda i: ay - i["center"][1])
                        safe_name = re.sub(
                            r'[\\/:"*?<>|]+',
                            "_",
                            f"{pdf_name}_p{page_num}_{pn}_{best_img['xref']}.png",
                        )
                        img_path = os.path.join(image_output_dir, safe_name)

                        if not os.path.exists(img_path):
                            try:
                                pix = fitz.Pixmap(doc, best_img["xref"])
                                if pix.n - pix.alpha > 3:
                                    pix = fitz.Pixmap(fitz.csRGB, pix)
                                pix.save(img_path)
                                pix = None
                            except Exception as e:
                                self.log(f"保存图片 {safe_name} 失败: {e}")

                        if os.path.exists(img_path):
                            item["Image_Path"] = os.path.join(
                                os.path.basename(image_output_dir), safe_name
                            )

                for name in field_names:
                    item[name] = self._clean_field_value(item[name])

                has_field_value = any(item[name] for name in field_names)
                if item["P/N"] and (has_field_value or item["Image_Path"]):
                    if not any(
                        r["P/N"] == item["P/N"] and r["Image_Path"] == item["Image_Path"]
                        for r in results
                    ):
                        results.append(item)

        doc.close()
        return results

    def convert(self, pdf_file_paths, output_xlsx_path):
        all_data = []
        excel_cfg = self.template.get("excel", {})
        sheet_name = excel_cfg.get("sheet_name", "Sheet1")
        image_dir_name = excel_cfg.get("image_dir_name", "images")
        image_scale = excel_cfg.get("image_scale", 0.15)
        row_height = excel_cfg.get("row_height", 80)

        base_dir = os.path.dirname(output_xlsx_path) or os.getcwd()
        os.makedirs(base_dir, exist_ok=True)
        image_output_dir = os.path.join(base_dir, image_dir_name)
        os.makedirs(image_output_dir, exist_ok=True)

        template_name = self.template.get("name", "Custom Template")
        self.log(f"使用模板: {template_name}")

        for pdf_path in pdf_file_paths:
            filename = os.path.basename(pdf_path)
            self.log(f"正在处理: {filename}")
            try:
                items = self.extract_from_pdf(pdf_path, image_output_dir)
                all_data.extend(items)
                self.log(f"   -> 发现 {len(items)} 个零件")
            except Exception as e:
                self.log(f"处理 {filename} 时出错: {e}")

        if not all_data:
            self.log("未发现有效数据")
            self.set_progress(100)
            return all_data

        self.log(f"开始生成 Excel 文件: {output_xlsx_path}")
        field_names = [f["name"] for f in self.template.get("fields", [])]
        columns = ["P/N"] + field_names + ["Image_Path"]
        df = pd.DataFrame(all_data, columns=columns)

        writer = pd.ExcelWriter(output_xlsx_path, engine="xlsxwriter")
        df.to_excel(writer, index=False, sheet_name=sheet_name)

        worksheet = writer.sheets[sheet_name]

        num_text_cols = 1 + len(field_names)
        image_path_col = num_text_cols
        product_image_col = num_text_cols + 1

        worksheet.set_column(0, num_text_cols - 1, 25)
        worksheet.set_column(image_path_col, image_path_col, 40)
        worksheet.set_column(product_image_col, product_image_col, 20)
        worksheet.write(0, product_image_col, "Product Image")

        total_rows = len(df)
        for row_num, img_path in enumerate(df["Image_Path"], start=1):
            self.set_progress(50 + (row_num / total_rows) * 50)
            if not isinstance(img_path, str) or not img_path:
                continue

            full_img_path = os.path.join(base_dir, img_path)

            if os.path.exists(full_img_path):
                worksheet.set_row(row_num, row_height)
                worksheet.insert_image(
                    row_num,
                    product_image_col,
                    full_img_path,
                    {
                        "x_scale": image_scale,
                        "y_scale": image_scale,
                        "x_offset": 5,
                        "y_offset": 5,
                        "object_position": 1,
                    },
                )

        writer.close()
        self.set_progress(100)
        self.log(f"成功完成！生成的 Excel 文件：{output_xlsx_path}")
        self.log(f"总计提取零件: {len(all_data)}")
        return all_data


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Convert structured PDF parts catalogs to Excel (.xlsx) with extracted images."
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="Input PDF file path(s) to convert.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="extracted_parts.xlsx",
        help="Output Excel (.xlsx) path (default: extracted_parts.xlsx).",
    )
    parser.add_argument(
        "-t",
        "--template",
        default=None,
        help="Path to a JSON extraction template (defaults to templates/default_catalog.json).",
    )
    return parser


def main(argv=None):
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    missing = [p for p in args.inputs if not os.path.isfile(p)]
    if missing:
        parser.error(f"Input PDF file(s) not found: {', '.join(missing)}")

    if args.template and not os.path.isfile(args.template):
        parser.error(f"Template file not found: {args.template}")

    engine = PDFConverterEngine(template_path=args.template)
    engine.convert(args.inputs, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
