import fitz
import os

pdf_path = '/Users/cxxvc/Desktop/2026forlift/2026 Forklift parts catalog  Forforce/2026 Forklift parts catalog  Forforce_1.pdf'
output_dir = '图片'
os.makedirs(output_dir, exist_ok=True)

doc = fitz.open(pdf_path)
page = doc[0]
image_list = page.get_images(full=True)

print(f"Found {len(image_list)} images on page 1")

for img_index, img in enumerate(image_list):
    xref = img[0]
    base_image = doc.extract_image(xref)
    image_bytes = base_image["image"]
    image_ext = base_image["ext"]
    
    # Get image location on page
    img_rects = page.get_image_rects(xref)
    if img_rects:
        rect = img_rects[0]
    else:
        rect = (0,0,0,0)
    
    filename = f"p1_img_{img_index}_{rect[0]:.0f}_{rect[1]:.0f}.{image_ext}"
    with open(os.path.join(output_dir, filename), "wb") as f:
        f.write(image_bytes)
    print(f"Saved {filename} at {rect}")
