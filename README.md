# anything-to-markdown

将不同格式的文件转换成适合 AI 阅读、检索和引用的 Markdown。项目提供可扩展的转换基座，统一处理文档解析、图片 OCR 和音视频语音转写的输出，并保留页码、时间戳等来源信息。

## 项目状态

支持本地 TXT、Markdown、PDF 和图片转换。PDF 按页提取原生文本，扫描页可交给本地 OCR。

## 计划支持的输入

| 输入 | 转换方式 | 计划阶段 |
| --- | --- | --- |
| TXT、Markdown | 解码纯文本，保留已有 Markdown 结构 | 已实现 |
| 含文本层的 PDF | 按页提取文本，保留页码 | 已实现 |
| 扫描 PDF、混合 PDF、单帧 PNG/JPEG/BMP/WebP/TIFF | 按页或按图片执行 OCR | 已实现 |
| 常见音频、含音轨的视频 | 提取音轨并转写，按时间段组织内容 | 下一阶段 |
| DOCX、PPTX、XLSX、HTML | 按格式保留标题、列表、表格等结构 | 后续扩展 |

## 转换结果

- 每个输入文件对应一份 Markdown，可直接交给下游 AI 系统。
- 同批生成的 JSON 元数据记录转换状态、来源位置和警告，供程序判断内容是否完整。
- 转换器需要导出图片等资源时，使用相对路径从 Markdown 引用。

首版以本地文件、本地处理、单文件转换为主。批量队列、Web 服务、语义摘要和向量索引留给后续阶段或调用方。

## 快速开始

需要 Python 3.10 或更高版本。在仓库根目录安装后，指定源文件和一个尚未存在的结果目录。

```sh
python -m pip install -e .
anything-to-markdown notes.txt --output-dir converted-notes
```

也可以运行 `python -m anything_to_markdown` 并传入相同参数。默认读取 UTF-8，兼容 UTF-8 BOM。其他编码可通过 `--encoding` 指定。两个产物均以 UTF-8 写入。

```python
from anything_to_markdown import ConversionOptions, convert

result = convert("notes.txt", "converted-notes-api", ConversionOptions(encoding="utf-8"))
if result.status == "success":
    print(result.markdown_path)
else:
    for diagnostic in result.diagnostics:
        print(diagnostic.message)
```

### PDF 和图片 OCR

```powershell
python -m pip install -e ".[pdf]"
anything-to-markdown report.pdf -o converted-report
anything-to-markdown scan.png -o converted-scan --ocr-language chi_sim --ocr-language eng
```

只处理独立图片时可安装 `.[ocr]`。默认 OCR 后端使用本机 Tesseract，默认语言为 `eng`。需要中文简体时安装 `chi_sim` 语言数据，并用 `tesseract --list-langs` 检查可用语言。可将 Tesseract 加入 PATH，或通过 `--tesseract-executable` 传入可执行文件路径。纯文本 PDF 的自动模式在每一页都能提取原生文本时无需 Tesseract。Windows 安装入口见 [Tesseract 下载说明](https://github.com/tesseract-ocr/tessdoc/blob/main/Downloads.md)。

自动模式按页选择原生提取或 OCR。如果同一页既有可提取文字又有扫描图中的文字，用 `--ocr-mode always` 对所有页执行 OCR。可用 `--pdf-dpi` 调整渲染分辨率，用 `--ocr-timeout` 设置单次识别的超时时间。PDF 的页码和提取方式会写入元数据。若部分页面失败但仍有可用正文，结果目录会包含已提取内容，CLI 返回 `2`。

开发者可通过 `convert(..., ocr_backend=backend)` 替换 OCR 引擎。接口及后续 Windows 到 Mac mini 的调用方式见 [OCR 后端设计](docs/architecture.md#ocr-后端)。

转换流程、目录布局、接口契约和阶段验收见 [基础架构设计](docs/architecture.md)。

项目采用 [MIT 许可证](LICENSE)。
