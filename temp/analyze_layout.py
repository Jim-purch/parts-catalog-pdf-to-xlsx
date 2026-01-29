import fitz
import json

pdf_path = '/Users/cxxvc/Desktop/2026forlift/2026 Forklift parts catalog  Forforce/2026 Forklift parts catalog  Forforce_1.pdf'
doc = fitz.open(pdf_path)
page = doc[0]

# 获取详细的字典格式文本
text_dict = page.get_text("dict")

# 只保存前 20 个块的详细信息，以免输出过大
sample_blocks = text_dict["blocks"][:30]

with open('dict_debug.json', 'w', encoding='utf-8') as f:
    json.dump(sample_blocks, f, ensure_ascii=False, indent=2)

print("已提取前30个文本块的详细字典信息到 dict_debug.json")
