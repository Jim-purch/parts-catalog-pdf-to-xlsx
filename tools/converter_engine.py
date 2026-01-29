import fitz
import os
import csv
import re
import pandas as pd
import xlsxwriter

class PDFConverterEngine:
    def __init__(self, progress_callback=None, log_callback=None):
        self.progress_callback = progress_callback
        self.log_callback = log_callback

    def log(self, message):
        if self.log_callback:
            self.log_callback(message)
        else:
            print(message)

    def set_progress(self, value):
        if self.progress_callback:
            self.progress_callback(value)

    def is_part_number(self, text):
        clean = re.sub(r'[^0-9]', '', text)
        return 7 <= len(clean) <= 12

    def extract_from_pdf(self, pdf_path, image_output_dir):
        results = []
        doc = fitz.open(pdf_path)
        pdf_name = os.path.basename(pdf_path)
        total_pages = len(doc)
        
        for page_num in range(total_pages):
            self.set_progress((page_num / total_pages) * 50)  # First 50% for extraction
            page = doc[page_num]
            words = page.get_text("words")
            
            anchors = []
            for w in words:
                text = w[4]
                if self.is_part_number(text):
                    anchors.append({
                        "text": text,
                        "bbox": w[:4],
                        "center": ((w[0]+w[2])/2, (w[1]+w[3])/2)
                    })
            
            page_images = []
            page_rect = page.rect
            page_area = page_rect.width * page_rect.height
            
            for img_info in page.get_images(full=True):
                xref = img_info[0]
                rects = page.get_image_rects(xref)
                if rects:
                    rect = rects[0]
                    
                    # Filtering Logic
                    img_width = rect.width
                    img_height = rect.height
                    img_area = img_width * img_height
                    
                    # 1. Skip if image is too large (likely a background)
                    if img_area > page_area * 0.4:
                        continue
                        
                    # 2. Skip if image covers almost full width or height
                    if img_width > page_rect.width * 0.9 or img_height > page_rect.height * 0.9:
                        continue
                        
                    # 3. Skip if image is extremely thin or short (decoration lines/borders)
                    if img_width < 10 or img_height < 10:
                        continue
                        
                    # 4. Skip if aspect ratio is too extreme (not a typical product photo)
                    aspect_ratio = img_width / img_height if img_height != 0 else 0
                    if aspect_ratio > 5 or aspect_ratio < 0.2:
                        continue

                    page_images.append({
                        "xref": xref,
                        "rect": rect,
                        "center": ((rect[0]+rect[2])/2, (rect[1]+rect[3])/2)
                    })

            for anchor in anchors:
                pn = anchor["text"]
                ax, ay = anchor["center"]
                
                item = {
                    "P/N": pn,
                    "Name": "",
                    "Brand": "",
                    "Package": "",
                    "Image_Path": ""
                }
                
                for w in words:
                    wx, wy = (w[0]+w[2])/2, (w[1]+w[3])/2
                    if abs(wx - ax) < 60:
                        dy = wy - ay
                        text = w[4]
                        
                        if text == pn or self.is_part_number(text): continue
                        if any(k in text for k in ["P/N", "ISO"]): continue
                        
                        if 15 < dy < 55:
                            item["Name"] = (item["Name"] + " " + text).strip()
                        elif 55 <= dy < 85:
                            item["Brand"] = (item["Brand"] + " " + text).strip()
                        elif 85 <= dy < 130:
                            item["Package"] = (item["Package"] + " " + text).strip()

                if page_images:
                    relevant_imgs = [
                        img for img in page_images 
                        if img["center"][1] < ay and abs(img["center"][0] - ax) < 100
                    ]
                    if relevant_imgs:
                        best_img = min(relevant_imgs, key=lambda i: ay - i["center"][1])
                        img_filename = f"{pdf_name}_p{page_num}_{pn}_{best_img['xref']}.png".replace("/", "_")
                        img_path = os.path.join(image_output_dir, img_filename)
                        
                        if not os.path.exists(img_path):
                            try:
                                pix = fitz.Pixmap(doc, best_img["xref"])
                                if pix.n - pix.alpha > 3:
                                    pix = fitz.Pixmap(fitz.csRGB, pix)
                                pix.save(img_path)
                                pix = None
                            except: pass
                        
                        item["Image_Path"] = os.path.join(os.path.basename(image_output_dir), img_filename)
                
                for key in ["Name", "Brand", "Package"]:
                    item[key] = item[key].replace("Name", "").replace("Brand", "").replace("Package", "").strip()

                if item["P/N"] and (item["Name"] or item["Image_Path"]):
                    if not any(r["P/N"] == item["P/N"] and r["Image_Path"] == item["Image_Path"] for r in results):
                        results.append(item)
                    
        doc.close()
        return results

    def convert(self, pdf_file_paths, output_xlsx_path):
        all_data = []
        base_dir = os.path.dirname(output_xlsx_path)
        image_output_dir = os.path.join(base_dir, "图片")
        os.makedirs(image_output_dir, exist_ok=True)

        for i, pdf_path in enumerate(pdf_file_paths):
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
            return

        self.log(f"开始生成 Excel 文件: {output_xlsx_path}")
        df = pd.DataFrame(all_data)
        
        writer = pd.ExcelWriter(output_xlsx_path, engine='xlsxwriter')
        df.to_excel(writer, index=False, sheet_name='Sheet1')
        
        workbook  = writer.book
        worksheet = writer.sheets['Sheet1']
        
        worksheet.set_column('A:D', 25)
        worksheet.set_column('E:E', 40)
        worksheet.set_column('F:F', 20)
        worksheet.write('F1', 'Product Image')
        
        total_rows = len(df)
        for row_num, img_path in enumerate(df['Image_Path'], start=1):
            self.set_progress(50 + (row_num / total_rows) * 50)  # Remaining 50% for Excel generation
            if not isinstance(img_path, str) or not img_path:
                continue
                
            full_img_path = os.path.join(base_dir, img_path)
            
            if os.path.exists(full_img_path):
                worksheet.set_row(row_num, 80)
                worksheet.insert_image(row_num, 5, full_img_path, {
                    'x_scale': 0.15, 
                    'y_scale': 0.15,
                    'x_offset': 5,
                    'y_offset': 5,
                    'object_position': 1
                })
        
        writer.close()
        self.set_progress(100)
        self.log(f"成功完成！生成的 Excel 文件：{output_xlsx_path}")
        self.log(f"总计提取零件: {len(all_data)}")
