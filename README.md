# PDF 零件目录转 Excel 工具

一个能够从 PDF 零件目录中自动提取零件信息（零件号及自定义字段）并匹配插入对应产品图片到 Excel 的开源 Python 工具。所有提取规则均已外置为可配置的 JSON 模板，无需修改 Python 代码即可适配不同供应商的目录版式。

## 功能特性

- 📄 **批量处理**: 支持一次选择或传入多个 PDF 目录文件
- 🧩 **JSON 模板驱动**: 零件号规则（正则或位数范围）、字段纵向区间、过滤关键词、图片过滤阈值、Excel 样式均通过 JSON 配置
- 🖼️ **智能图片匹配**: 自动过滤背景图与装饰线，匹配并嵌入每个零件对应的产品图片
- 🖥️ **GUI + CLI 双模式**: 提供 Tkinter 图形界面（含模板选择器）与标准命令行工具
- ✅ **可复用与可测试**: 支持部分字段覆写的深度合并模板机制，内置 `unittest` 单元测试

## 技术栈

- Python 3.x
- PyMuPDF (`fitz`) - PDF 文本与图片解析
- Pandas - 数据结构化处理
- XlsxWriter - Excel 生成与图片嵌入
- Tkinter - 桌面 GUI 界面

## 目录结构

```
parts-catalog-pdf-to-xlsx/
├── templates/
│   └── default_catalog.json       # 默认网格型目录提取模板
├── tools/
│   ├── converter_engine.py        # 核心转换引擎与 CLI 入口
│   └── gui_tool.py                # Tkinter GUI 界面
├── tests/
│   └── test_converter_engine.py   # 单元测试
├── requirements.txt               # Python 依赖列表
├── LICENSE                        # MIT 许可证
└── README.md
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

### 1. GUI 模式（推荐）

```bash
python tools/gui_tool.py
```

1. 点击 **选择 PDF 文件**，选择一个或多个 PDF 目录文件
2. 在 **模板配置 (JSON)** 中确认默认模板（`templates/default_catalog.json`），或点击 **选择模板** 加载自定义 `.json` 模板
3. 选择输出目录（默认与第一个 PDF 文件同目录）
4. 点击 **开始转换**，完成后将在输出目录生成 `extracted_parts.xlsx` 与提取的图片目录

### 2. 命令行模式（CLI）

```bash
# 使用默认模板转换单个或多个 PDF
python tools/converter_engine.py catalog1.pdf catalog2.pdf -o output.xlsx

# 指定自定义 JSON 模板
python tools/converter_engine.py input1.pdf input2.pdf -o output.xlsx --template templates/default_catalog.json
```

### 3. Python API 调用

```python
from tools.converter_engine import PDFConverterEngine

# 使用默认模板（完全向后兼容无参调用）
engine = PDFConverterEngine()
engine.convert(["file1.pdf", "file2.pdf"], "output/extracted_parts.xlsx")

# 或传入自定义模板文件 / 局部配置覆写
custom_engine = PDFConverterEngine(
    template_path="templates/my_vendor.json",
    template_config={"excel": {"sheet_name": "Parts"}},
)
custom_engine.convert(["vendor_catalog.pdf"], "output/vendor_parts.xlsx")
```

## JSON 模板配置说明

默认模板位于 [`templates/default_catalog.json`](templates/default_catalog.json)：

```json
{
  "name": "Default Grid Parts Catalog",
  "part_number": {
    "regex": null,
    "clean_non_digits": true,
    "min_digits": 7,
    "max_digits": 12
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
    "max_aspect_ratio": 5.0
  },
  "fields": [
    { "name": "Name", "dy_min": 15, "dy_max": 55 },
    { "name": "Brand", "dy_min": 55, "dy_max": 85 },
    { "name": "Package", "dy_min": 85, "dy_max": 130 }
  ],
  "excel": {
    "sheet_name": "Sheet1",
    "image_dir_name": "images",
    "image_scale": 0.15,
    "row_height": 80
  }
}
```

### 配置项说明

| 配置项 | 说明 |
| --- | --- |
| `name` | 模板名称（会在日志中输出） |
| `part_number.regex` | 零件号正则表达式（如 `"^[A-Z]{2}-\\d{4,6}$"`）；为 `null` 时回退到数字位数范围匹配 |
| `part_number.clean_non_digits` | 无正则时是否先剔除非数字字符再检查位数 |
| `part_number.min_digits` / `max_digits` | 无正则时允许的零件号最小/最大数字位数 |
| `exclude_keywords` | 字段提取时需跳过的关键词列表（如表头、认证标识） |
| `strip_labels` | 从提取结果中清洗掉的字段前缀标签 |
| `x_tolerance` | 文本与零件号锚点的最大水平中心偏移（pt） |
| `image_x_tolerance` | 图片与零件号锚点的最大水平中心偏移（pt） |
| `image_filter` | 过滤背景大图、整行横幅、装饰细线与极端宽高比图片的阈值 |
| `fields` | 动态字段定义数组，每项包含列名 `name` 及相对零件号锚点的纵向区间 `[dy_min, dy_max)`；Excel 输出列将自动按此生成 |
| `excel` | Excel 工作表名称 `sheet_name`、图片子目录名 `image_dir_name`、插入缩放比例 `image_scale` 与行高 `row_height` |

### 如何适配新的供应商目录

只需新建一个 JSON 文件并覆写有差异的字段（未填写的配置会自动与默认模板深度合并），无需修改任何 Python 代码：

```json
{
  "name": "Vendor X Catalog",
  "part_number": {
    "regex": "^[A-Z]{2}-\\d{4,6}$"
  },
  "strip_labels": ["Desc", "Spec"],
  "fields": [
    { "name": "Description", "dy_min": 15, "dy_max": 50 },
    { "name": "Spec", "dy_min": 50, "dy_max": 95 }
  ],
  "excel": {
    "sheet_name": "VendorX"
  }
}
```

然后通过 `--template vendor_x.json` 或 GUI 的 **选择模板** 按钮即可使用。

## 转换结果

生成的 Excel 文件会按模板的 `fields` 动态生成列，默认模板输出以下列：

- **P/N**: 零件号
- **Name**: 零件名称
- **Brand**: 品牌
- **Package**: 封装
- **Image_Path**: 图片相对路径（位于输出目录下的 `images/` 文件夹，可通过 `excel.image_dir_name` 自定义）
- **Product Image**: 嵌入的零件图片

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## 项目地址

```
https://github.com/Jim-purch/parts-catalog-pdf-to-xlsx.git
```

## 许可证

MIT License
