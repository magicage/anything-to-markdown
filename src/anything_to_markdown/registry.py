from typing import Protocol

from .backends import OcrBackend
from .backends.tesseract import TesseractBackend
from .converters.image import ImageConverter
from .converters.pdf import PdfConverter
from .converters.text import TextConverter
from .models import ConversionError, ConversionOptions, Document, Source


class Converter(Protocol):
    name: str

    def extract(self, source: Source, context: ConversionOptions) -> Document: ...


class ConverterRegistry:
    def __init__(self) -> None:
        self._converters: dict[str, Converter] = {}

    def register(self, format_name: str, converter: Converter) -> None:
        if format_name in self._converters:
            raise ValueError(f"Converter already registered for {format_name}")
        self._converters[format_name] = converter

    def get(self, format_name: str) -> Converter:
        try:
            return self._converters[format_name]
        except KeyError as exc:
            raise ConversionError("unsupported_format", f"Unsupported file format: {format_name}") from exc


def build_registry(ocr_backend: OcrBackend | None = None) -> ConverterRegistry:
    backend = TesseractBackend() if ocr_backend is None else ocr_backend
    registry = ConverterRegistry()
    text_converter = TextConverter()
    registry.register("text", text_converter)
    registry.register("markdown", text_converter)
    registry.register("pdf", PdfConverter(backend))
    registry.register("image", ImageConverter(backend))
    return registry


default_registry = build_registry()
