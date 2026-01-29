import pandas as pd
import os

# 配置路径
base_dir = '/Users/cxxvc/Desktop/2026forlift'
csv_input_path = os.path.join(base_dir, 'forklift_parts.csv')
xlsx_output_path = os.path.join(base_dir, 'forklift_parts.xlsx')

def insert_images():
    # 读取 CSV
    df = pd.read_csv(csv_input_path)
    
    # 创建 Excel 写入器
    writer = pd.ExcelWriter(xlsx_output_path, engine='xlsxwriter')
    df.to_excel(writer, index=False, sheet_name='Sheet1')
    
    workbook  = writer.book
    worksheet = writer.sheets['Sheet1']
    
    # 设置列宽
    worksheet.set_column('A:D', 25)
    worksheet.set_column('E:E', 40) # 路径列
    worksheet.set_column('F:F', 20) # 图片展示列
    
    # 标题
    worksheet.write('F1', 'Product Image')
    
    # 图片缩放设置
    image_width = 140
    image_height = 100
    
    print(f"开始将图片插入 Excel...")

    for row_num, img_path in enumerate(df['Image_Path'], start=1):
        # 检查是否为 NaN (float) 或空字符串
        if not isinstance(img_path, str) or not img_path:
            continue
            
        full_img_path = os.path.join(base_dir, img_path)
        
        if os.path.exists(full_img_path):
            # 设置行高以容纳图片
            worksheet.set_row(row_num, 80)
            
            # 插入图片
            # x_scale 和 y_scale 可以根据需要调整
            worksheet.insert_image(row_num, 5, full_img_path, {
                'x_scale': 0.15, 
                'y_scale': 0.15,
                'x_offset': 5,
                'y_offset': 5,
                'object_position': 1 # 随单元格移动但大小不变
            })
        else:
            print(f"警告：图片未找到: {full_img_path}")

    writer.close()
    print(f"Excel 文件已生成：{xlsx_output_path}")

if __name__ == "__main__":
    insert_images()
