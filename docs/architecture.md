# 基础架构设计

## 设计目标

统一文档解析、OCR 和音视频语音转写的调用方式，将提取结果渲染为可读 Markdown，并保留用于原文定位的信息。新增格式主要通过注册转换器实现，替换 OCR 或语音转写引擎主要通过注入后端实现。

首版以 Python 包和本地 CLI 为交付形式。PDF 解析与渲染使用 PDFium，图片解码使用 Pillow，默认 OCR 后端通过独立进程调用本地 Tesseract。重型依赖按功能安装。语音模型留待音视频阶段选型。

## 转换流程

```mermaid
flowchart LR
    A[CLI 或 Python API] --> B[校验输入与识别格式]
    B --> C[按格式选择转换器]
    C --> D[解析文档或提取音轨]
    D --> E[结构化文档]
    D -->|需要识别| F[OCR 或语音转写后端]
    F --> E
    E --> G[Markdown 渲染与元数据生成]
    G --> H[写入结果目录]
```

1. 入口接收本地路径、目标目录和转换选项，检查输入是否为普通文件。探测器优先使用可验证的文件签名或解析器探测，扩展名只用于补充判断。短文本缺少签名时，使用扩展名与解码验证。
2. 注册表将已识别格式映射到转换器。转换器处理特定格式，将内容转换为统一文档模型，并在需要时调用 OCR 或语音转写后端。
3. 渲染器根据文档模型生成 Markdown，产物写入器生成 JSON 元数据、保存资源并发布完整结果目录。CLI 和 Python API 共用这条流程。

## 核心接口与文档模型

| 接口或数据类型 | 职责 |
| --- | --- |
| `convert(source, output_dir, options) -> ConversionResult` | 公共入口，负责校验、调度、渲染、持久化和结果汇总 |
| `Converter.extract(source, context) -> Document` | 按格式提取内容，输出有序块、资源和按位置记录的警告 |
| `OcrBackend.recognize(image, options) -> OcrResult` | 接收 PNG 字节及语言、超时设置，返回文本和引擎标识，可附版本 |
| `AsrBackend.transcribe(audio, options) -> Transcript` | 返回按时间排序的转写片段，包含开始和结束时间及文本 |
| `Document` | 包含来源信息、有序内容块、资源和诊断 |
| `ConversionResult` | 包含状态、产物路径以及警告或错误 |

内容块包含类型、内容和可选定位信息。类型包括段落、标题、列表、表格、资源引用和转写片段。原生 Markdown 使用专用内容块保留原文语法。PDF 页码从 1 开始，音视频时间戳以源媒体起点为零点，内部统一使用毫秒。Markdown 展示页码或片段起始时间，JSON 记录对应块的完整定位和提取方法（例如 `native`、`ocr`、`asr`）。没有可靠来源的数据省略相应字段。

## 格式处理策略

- **PDF**按页处理。自动模式优先提取可用的原生文本，在文本缺失或明显乱码时将该页渲染为图片并执行 OCR，避免整页结果重复。对于同页包含正常文本层和扫描内容的情况，首版提供强制整页 OCR 选项，区域级识别和合并留待后续实现。
- **图片**通过与 PDF 共用的 OCR 接口识别，保留后端返回的文本顺序。语言提示由调用方传入。单帧图片先按 EXIF 方向校正并合成白色背景，再转为 PNG 送入后端。
- **音视频**先解码为语音引擎所需的音频格式，再执行转写。长音频按段处理时，将片段时间偏移换算回源文件时间轴。视频无音轨时返回明确错误。字幕提取、说话人分离和画面 OCR 属于后续能力。
- **文本与 Markdown**默认按 UTF-8 解码，支持指定编码。纯文本内容按 Markdown 文本处理，原生 Markdown 保留语法。

## OCR 后端

默认后端通过标准输入向 Tesseract 传递一张 PNG，并从标准输出读取 UTF-8 文本。PDF 的探测、逐页渲染、页码关联、状态汇总和结果写入都在调用方完成。PDFium 调用串行执行，OCR 调用在 PDFium 锁之外。PDF 和独立图片共用后端，Python API 允许为每次转换注入不同实例。

```python
from anything_to_markdown import ConversionOptions, convert
from anything_to_markdown.backends.tesseract import TesseractBackend

result = convert(
    "report.pdf",
    "converted-report",
    ConversionOptions(ocr_languages=("chi_sim", "eng")),
    ocr_backend=TesseractBackend(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
)
```

自定义后端可直接实现 `recognize(image: bytes, options: OcrOptions) -> OcrResult`。接口类型在 `anything_to_markdown.backends`，可预期的运行错误通过 `anything_to_markdown.models.ConversionError` 返回给转换管线。默认每次调用超时 60 秒。OCR 文本以页为单位保存，行框、置信度和语言检测结果可在后续扩展。

后续可在 Windows 端实现 HTTP 适配器，通过相同接口将单页 PNG 和语言提示传给 Mac mini，再把响应转换为 `OcrResult`。适配器负责端点配置、鉴权、请求超时和错误转换。Mac 端只需接收页图，不依赖共享 Windows 路径。PDFium 和本地 Tesseract 的使用分别参照 [pypdfium2 API](https://pypdfium2.readthedocs.io/en/stable/python_api.html) 和 [Tesseract 命令手册](https://github.com/tesseract-ocr/tesseract/blob/main/doc/tesseract.1.asc)。

Whisper 可在音视频阶段通过独立的 `AsrBackend` 接入，同样使用本地或远程适配器。LLM 可作为下游处理服务，接收生成的 Markdown。

## 产物与失败处理

`output_dir` 指定本次转换的结果目录，计划包含以下文件。

```text
output_dir/
  document.md
  metadata.json
  assets/          # 有导出资源时才创建
```

元数据记录文档模型版本、输入文件名与格式、转换器及已有的引擎版本、状态、按顺序排列的块定位和诊断。资源路径相对于 `document.md`，归一化后必须位于结果目录内。

| 状态 | 行为 | CLI 退出码 |
| --- | --- | --- |
| `success` | 发布完整产物 | 0 |
| `partial` | 发布已提取内容，标明失败页或时间段 | 2 |
| `failed` | 返回错误，结果目录不发布 | 1 |

必需依赖缺失、输入损坏到无法读取或格式不受支持时直接报错。页级或时间段级处理失败时，若其余内容可用则返回 `partial`。写入器在目标父目录创建独立临时目录，全部写入后通过同文件系统的目录重命名发布。目标已存在时返回冲突，重试可指定新目录。发布失败清理本次临时产物。

转换器按页或按音频段处理，避免一次加载完整的长文档或长媒体。给渲染分辨率、页数、解压大小、媒体时长和后端调用时间设置可配置限制。调用外部进程时传入独立参数并使用独立临时目录。首版转换过程使用本地后端，源文件只读。

## 拟定代码布局

```text
src/anything_to_markdown/
  cli.py            # 参数解析和退出码
  pipeline.py       # 公共入口和流程编排
  detection.py      # 输入格式探测
  registry.py       # 格式到转换器的映射
  models.py         # 文档、内容块、定位、转换结果
  converters/       # 文本、PDF、图片及后续媒体转换器
  backends/         # OCR、转写和媒体解码适配器
  rendering/        # Markdown 和元数据渲染
  output.py         # 资源写入与结果发布
tests/
```

## 实施顺序与验收

1. **打通基础流程。** 实现公共入口、注册表、文档模型、Markdown 渲染、元数据和 CLI。以 TXT 和 Markdown 为样本，验证两种入口产生一致内容，目标冲突和解码失败返回明确错误。
2. **完成首版。** 接入 PDF 文本提取和至少一种本地 OCR 后端。验证文本 PDF、纯扫描 PDF、混合 PDF 和独立图片的输出，检查页码及提取方法。模拟单页失败，检查剩余内容、元数据与退出码是否一致。
3. **加入音视频。** 接入音轨解码和至少一种本地语音转写后端。用短音频、带音轨视频、无音轨视频及分段处理样本验证转写、绝对时间戳和错误状态。
4. **扩展文档格式。** 通过注册转换器接入办公文档、网页等类型，按格式补充结构保真测试。
