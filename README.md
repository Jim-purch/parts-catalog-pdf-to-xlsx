# PDF 零件目录转 Excel 工具

一个能够自动从 PDF 零件目录中提取零件信息（零件号、名称、品牌、封装）并插入对应图片到 Excel 的 Python 工具。

## 功能特性

- 📄 批量处理多个 PDF 文件
- 📊 自动提取零件信息：P/N、名称、品牌、封装
- 🖼️ 自动匹配并插入零件图片
- 🎨 美观的 GUI 界面
- 📈 实时转换进度显示
- 📝 详细的日志输出

## 技术栈

- Python 3.x
- PyMuPDF (fitz) - PDF 处理
- Pandas - 数据处理
- XlsxWriter - Excel 生成
- Tkinter - GUI 界面

## 目录结构

```
parts-catalog-pdf-to-xlsx/
├── tools/
│   ├── converter_engine.py  # 核心转换引擎
│   └── gui_tool.py          # GUI 界面
├── requirements.txt         # Python 依赖列表
├── LICENSE                  # MIT 许可证
└── README.md
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

### GUI 模式（推荐）

```bash
python tools/gui_tool.py
```

1. 点击"选择 PDF 文件"按钮，选择一个或多个 PDF 文件
2. 选择输出目录（默认与第一个 PDF 文件同目录）
3. 点击"开始转换"按钮
4. 等待转换完成，生成的 Excel 文件名为 `extracted_parts.xlsx`

### 命令行模式

可以直接调用 `converter_engine.py` 进行批量转换：

```python
from converter_engine import PDFConverterEngine

engine = PDFConverterEngine()
pdf_files = ["file1.pdf", "file2.pdf"]
output_path = "output/extracted_parts.xlsx"
engine.convert(pdf_files, output_path)
```

## 转换结果

生成的 Excel 文件包含以下列：

- **P/N**: 零件号
- **Name**: 零件名称
- **Brand**: 品牌
- **Package**: 封装
- **Image_Path**: 图片路径
- **Product Image**: 插入的零件图片

## 工作原理

1. **PDF 解析**: 使用 PyMuPDF 读取 PDF 文件，提取文本和图片
2. **零件号识别**: 通过正则表达式识别 7-12 位数字的零件号
3. **信息提取**: 根据零件号位置，提取其下方的名称、品牌、封装信息
4. **图片匹配**: 匹配零件号上方的相关图片
5. **Excel 生成**: 使用 XlsxWriter 将数据和图片插入到 Excel 文件

## 注意事项

- 建议使用结构规范的网格型 PDF 零件目录，以获得最佳提取效果
- `tools/converter_engine.py` 中默认的纵向坐标偏移量（`dy`：`15 < dy < 55` 匹配名称、`55 <= dy < 85` 匹配品牌、`85 <= dy < 130` 匹配封装，横向对齐阈值 `abs(wx - ax) < 60`）以及 P/N 正则匹配规则（`is_part_number`，默认识别 7–12 位数字）是针对标准网格型零件目录调优的，可根据不同供应商的版式模板按需调整
- 图片将保存到输出目录下的"图片"文件夹
- 转换过程中会跳过背景图、装饰线等非零件图片

## 项目地址

```
https://github.com/Jim-purch/parts-catalog-pdf-to-xlsx.git
```

## 许可证

MIT License
