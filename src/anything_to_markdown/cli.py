import argparse
import sys

from .backends.tesseract import TesseractBackend
from .models import ConversionOptions
from .pipeline import convert


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert a local file to Markdown.")
    parser.add_argument("source", help="path to the source file")
    parser.add_argument("-o", "--output-dir", required=True, help="new directory for the result")
    parser.add_argument("--encoding", default=ConversionOptions().encoding, help="source text encoding")
    parser.add_argument("--ocr-mode", choices=("auto", "always"), default="auto", help="PDF OCR mode")
    parser.add_argument("--ocr-language", action="append", help="OCR language code, repeat for multiple languages")
    parser.add_argument("--ocr-timeout", type=float, default=60, help="seconds allowed per OCR call")
    parser.add_argument("--pdf-dpi", type=int, default=300, help="resolution for rendering PDF pages")
    parser.add_argument("--tesseract-executable", help="path to the Tesseract executable")
    args = parser.parse_args(argv)

    options = ConversionOptions(
        encoding=args.encoding,
        ocr_mode=args.ocr_mode,
        ocr_languages=tuple(args.ocr_language or ("eng",)),
        ocr_timeout=args.ocr_timeout,
        pdf_dpi=args.pdf_dpi,
    )
    backend = TesseractBackend(args.tesseract_executable) if args.tesseract_executable else None
    result = convert(args.source, args.output_dir, options, ocr_backend=backend)
    for diagnostic in result.diagnostics:
        page = diagnostic.location.page if diagnostic.location else None
        location = f" Page {page}:" if page is not None else ""
        print(f"{diagnostic.severity} [{diagnostic.code}]:{location} {diagnostic.message}", file=sys.stderr)
    if result.markdown_path is not None:
        print(result.markdown_path)
    return {"success": 0, "partial": 2, "failed": 1}[result.status]
