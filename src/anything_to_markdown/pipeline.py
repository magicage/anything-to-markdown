from math import isfinite
from pathlib import Path

from .backends import OcrBackend
from .detection import detect_format
from .models import ConversionError, ConversionOptions, ConversionResult, Diagnostic, Source
from .output import ensure_available, publish
from .registry import ConverterRegistry, build_registry, default_registry
from .rendering import render_markdown, render_metadata


def convert(
    source: str | Path,
    output_dir: str | Path,
    options: ConversionOptions | None = None,
    *,
    registry: ConverterRegistry | None = None,
    ocr_backend: OcrBackend | None = None,
) -> ConversionResult:
    """Convert a local file and publish its artifacts as one directory."""
    source_path = Path(source)
    requested_target = Path(output_dir).absolute()
    try:
        settings = options or ConversionOptions()
        if registry is not None and ocr_backend is not None:
            raise ConversionError("invalid_options", "Specify either a registry or an OCR backend.")
        if (
            settings.ocr_mode not in ("auto", "always")
            or not isfinite(settings.ocr_timeout) or settings.ocr_timeout <= 0
            or not 1 <= settings.pdf_dpi <= 1200
            or settings.max_pdf_pages < 1 or settings.max_image_pixels < 1
        ):
            raise ConversionError("invalid_options", "Invalid OCR mode, timeout, PDF DPI, or size limit.")
        if not source_path.is_file():
            raise ConversionError("invalid_source", f"Source must be a regular file: {source_path}")
        target = requested_target.parent.resolve() / requested_target.name
        ensure_available(target)
        format_name = detect_format(source_path)
        if registry is None:
            registry = default_registry if ocr_backend is None else build_registry(ocr_backend)
        converter = registry.get(format_name)
        document = converter.extract(Source(source_path, format_name), settings)
        status = "success"
        if any(item.severity == "error" for item in document.diagnostics):
            if not document.assets and not any(block.content.strip() for block in document.blocks):
                return ConversionResult("failed", diagnostics=document.diagnostics)
            status = "partial"

        markdown = render_markdown(document)
        metadata = render_metadata(document, converter.name, status)
        publish(target, markdown, metadata, document.assets)
        return ConversionResult(
            status, target / "document.md", target / "metadata.json", document.diagnostics
        )
    except ConversionError as exc:
        diagnostic = Diagnostic(exc.code, str(exc), severity="error")
    except (OSError, ValueError, RuntimeError) as exc:
        diagnostic = Diagnostic("io_error", str(exc), severity="error")
    return ConversionResult("failed", diagnostics=(diagnostic,))
