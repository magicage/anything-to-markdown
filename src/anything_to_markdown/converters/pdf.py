from contextlib import closing
from math import ceil, isfinite
from threading import Lock
from unicodedata import category

from ..backends import OcrBackend
from ..models import Block, ConversionError, ConversionOptions, Diagnostic, Document, Location, Source
from .image import recognize, to_png


# PDFium calls must not overlap, including calls for distinct documents.
PDFIUM_LOCK = Lock()


def extract_page(pdf, index: int, options: ConversionOptions, pdf_error: type[Exception]) -> str | bytes:
    with PDFIUM_LOCK, closing(pdf[index]) as page:
        if options.ocr_mode == "auto":
            try:
                with closing(page.get_textpage()) as text_page:
                    text = text_page.get_text_bounded(errors="replace").strip()
            except pdf_error:
                text = ""
            broken = sum(
                char == "\ufffd" or category(char) == "Co"
                or (not char.isprintable() and not char.isspace() and category(char) != "Cf")
                for char in text
            )
            if (
                text and broken / len(text) < 0.2
                and any(char.isprintable() and not char.isspace() for char in text)
            ):
                return text

        width, height = page.get_size()
        scale = options.pdf_dpi / 72
        if not all(isfinite(side) and side > 0 for side in (width, height)):
            raise ConversionError("pdf_page_failed", "PDF page has invalid dimensions.")
        if ceil(width * scale) * ceil(height * scale) > options.max_image_pixels:
            raise ConversionError("image_limit", "Rendered page exceeds the pixel limit. Try a lower PDF DPI.")
        with closing(page.render(scale=scale)) as bitmap:
            with bitmap.to_pil() as image:
                return to_png(image)


class PdfConverter:
    name = "pdfium"

    def __init__(self, backend: OcrBackend):
        self.backend = backend

    def extract(self, source: Source, context: ConversionOptions) -> Document:
        try:
            import pypdfium2 as pdfium
            import PIL.Image  # Required for page rendering.
        except ImportError as exc:
            raise ConversionError("dependency_missing", "Install the [pdf] extra for PDF conversion.") from exc

        try:
            with PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(source.path)
        except (pdfium.PdfiumError, OSError) as exc:
            raise ConversionError("pdf_failed", f"Could not open {source.path.name}: {exc}") from exc

        blocks = []
        diagnostics = []
        try:
            with PDFIUM_LOCK:
                count = len(pdf)
            if not 0 < count <= context.max_pdf_pages:
                raise ConversionError("pdf_page_limit", f"Expected 1 to {context.max_pdf_pages} pages, found {count}.")
            for index in range(count):
                location = Location(page=index + 1)
                try:
                    extracted = extract_page(pdf, index, context, pdfium.PdfiumError)
                    if isinstance(extracted, str):
                        block = Block(
                            "text", extracted, "native", location, "pdfium", str(pdfium.PDFIUM_INFO)
                        )
                    else:
                        block = recognize(self.backend, extracted, context, location)
                    blocks.append(block)
                except ConversionError as exc:
                    if exc.code in {"dependency_missing", "invalid_ocr_language"}:
                        raise
                    diagnostics.append(Diagnostic(exc.code, str(exc), "error", location))
                except (pdfium.PdfiumError, OSError) as exc:
                    diagnostics.append(Diagnostic("pdf_page_failed", str(exc), "error", location))
        finally:
            with PDFIUM_LOCK:
                pdf.close()

        return Document(source, tuple(blocks), diagnostics=tuple(diagnostics))
