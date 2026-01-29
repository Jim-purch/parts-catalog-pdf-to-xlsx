import fitz
import os
import csv
import re

# 配置路径
base_dir = '/Users/cxxvc/Desktop/2026forlift'
pdf_dir = os.path.join(base_dir, '2026 Forklift parts catalog  Forforce')
image_output_dir = os.path.join(base_dir, '图片')
csv_output_path = os.path.join(base_dir, 'forklift_parts.csv')

os.makedirs(image_output_dir, exist_ok=True)

def is_part_number(text):
    """判断是否为零件号 (纯数字，7-12位)"""
    clean = re.sub(r'[^0-9]', '', text)
    return 7 <= len(clean) <= 12

def get_words_on_page(page):
    """获取页面所有单词及详细坐标"""
    # x0, y0, x1, y1, word, block_no, line_no, word_no
    return page.get_text("words")

def extract_from_pdf(pdf_path):
    results = []
    doc = fitz.open(pdf_path)
    pdf_name = os.path.basename(pdf_path)
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        words = get_words_on_page(page)
        
        # 寻找锚点 (P/N 标签或零件号)
        # 布局规律：
        # P/N 或 ISO 标注在顶部
        # 紧接着是零件号
        # 往下依次是 Name, Brand, Package
        
        # 我们先找出所有看起来像零件号的词
        anchors = []
        for w in words:
            text = w[4]
            # 过滤掉日期、页码等小数字
            if is_part_number(text):
                anchors.append({
                    "text": text,
                    "bbox": w[:4],
                    "center": ((w[0]+w[2])/2, (w[1]+w[3])/2)
                })
        
        # 提取当前页的所有图片
        page_images = []
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            rects = page.get_image_rects(xref)
            if rects:
                rect = rects[0]
                page_images.append({
                    "xref": xref,
                    "rect": rect,
                    "center": ((rect[0]+rect[2])/2, (rect[1]+rect[3])/2)
                })

        for anchor in anchors:
            pn = anchor["text"]
            ax, ay = anchor["center"]
            
            # 定义该零件所属的范围
            # 垂直方向：向下约150像素，向上约150像素（找图片）
            # 水平方向：窄范围，约50像素
            
            item = {
                "P/N": pn,
                "Name": "",
                "Brand": "",
                "Package": "",
                "Image_Path": ""
            }
            
            # 寻找关联信息
            # 规则：
            # Name 通常在 P/N 下方 20-50 像素
            # Brand 通常在 P/N 下方 50-80 像素
            # Package 通常在 P/N 下方 80-120 像素
            
            # 我们寻找最近的带有关键字的词，或者在特定坐标范围内的词
            for w in words:
                wx, wy = (w[0]+w[2])/2, (w[1]+w[3])/2
                # 水平对齐
                if abs(wx - ax) < 60:
                    dy = wy - ay
                    text = w[4]
                    
                    # 排除自己
                    if text == pn or is_part_number(text): continue
                    if any(k in text for k in ["P/N", "ISO"]): continue
                    
                    if 15 < dy < 55: # Name 区域
                        if "Name" not in text:
                            item["Name"] = (item["Name"] + " " + text).strip()
                    elif 55 <= dy < 85: # Brand 区域
                        if "Brand" not in text:
                            item["Brand"] = (item["Brand"] + " " + text).strip()
                    elif 85 <= dy < 130: # Package 区域
                        if "Package" not in text:
                            item["Package"] = (item["Package"] + " " + text).strip()

            # 关联图片 (在零件号上方)
            if page_images:
                # 寻找在零件号上方且水平位置接近的图片
                relevant_imgs = [
                    img for img in page_images 
                    if img["center"][1] < ay and abs(img["center"][0] - ax) < 100
                ]
                if relevant_imgs:
                    # 取最近的一个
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
                    
                    item["Image_Path"] = f"图片/{img_filename}"
            
            # 清理 Name 等字段中的多余空格或特定关键字
            for key in ["Name", "Brand", "Package"]:
                item[key] = item[key].replace("Name", "").replace("Brand", "").replace("Package", "").strip()

            # 只要有 P/N 且不是空数据，就保存
            if item["P/N"] and (item["Name"] or item["Image_Path"]):
                # 简单的去重逻辑：如果同一页已经有类似的 P/N 了，跳过
                if not any(r["P/N"] == item["P/N"] and r["Image_Path"] == item["Image_Path"] for r in results):
                    results.append(item)
                
    doc.close()
    return results

def main():
    all_data = []
    pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]
    pdf_files.sort()
    
    print(f"开始使用优化算法处理 {len(pdf_files)} 个 PDF 文件...")
    
    for i, filename in enumerate(pdf_files):
        path = os.path.join(pdf_dir, filename)
        print(f"[{i+1}/{len(pdf_files)}] 正在处理: {filename}")
        try:
            items = extract_from_pdf(path)
            all_data.extend(items)
            print(f"   -> 发现 {len(items)} 个零件")
        except Exception as e:
            print(f"处理 {filename} 时出错: {e}")

    # 写入 CSV
    with open(csv_output_path, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=["P/N", "Name", "Brand", "Package", "Image_Path"])
        writer.writeheader()
        writer.writerows(all_data)
    
    print(f"\n提取完成！")
    print(f"总计提取零件: {len(all_data)}")
    
if __name__ == "__main__":
    main()
