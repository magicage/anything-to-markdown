import importlib.util
import json
import os
import subprocess
import sys
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from anything_to_markdown import ConversionOptions, convert
from anything_to_markdown.backends import OcrOptions, OcrResult
from anything_to_markdown.backends.tesseract import TesseractBackend
from anything_to_markdown.models import ConversionError


def write_text_pdf(path):
    stream = b"BT /F1 24 Tf 40 100 Td (Native PDF text) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n%s\nendobj\n" % (number, obj))
    xref = len(data)
    data.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(offsets) + 1))
    for offset in offsets:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    path.write_bytes(data)


class RecordingOcr:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def recognize(self, image, options):
        from PIL import Image

        with Image.open(BytesIO(image), formats=("PNG",)) as decoded:
            decoded.load()
        self.calls.append(options)
        if self.fail:
            raise ConversionError("ocr_timeout", "Backend timed out.")
        return OcrResult("Scanned page", "test-engine", "1")


class TesseractAdapterTests(unittest.TestCase):
    def test_passes_png_languages_and_timeout_to_process(self):
        with patch("anything_to_markdown.backends.tesseract.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "识别文本\n".encode(), b"")
            result = TesseractBackend("tesseract.exe").recognize(b"png", OcrOptions(("chi_sim", "eng"), 12))
            run.assert_called_once_with(
                ["tesseract.exe", "stdin", "stdout", "-l", "chi_sim+eng"],
                input=b"png", capture_output=True, timeout=12, check=False,
            )
        self.assertEqual(result, OcrResult("识别文本", "tesseract"))

    def test_timeout_returns_structured_error(self):
        with patch("anything_to_markdown.backends.tesseract.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("tesseract", 1)):
            with self.assertRaises(ConversionError) as error:
                TesseractBackend().recognize(b"png", OcrOptions(("eng",), 1))
        self.assertEqual(error.exception.code, "ocr_timeout")


@unittest.skipUnless(
    importlib.util.find_spec("pypdfium2") and importlib.util.find_spec("PIL"),
    "requires the pdf extra",
)
class PdfOcrTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image, ImageDraw, ImageFont

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.native = self.root / "native.pdf"
        self.scan = self.root / "scan.pdf"
        self.image = self.root / "scan.png"
        write_text_pdf(self.native)
        with Image.new("RGB", (600, 180), "white") as image:
            ImageDraw.Draw(image).text(
                (25, 50), "SCANNED PAGE", fill="black", font=ImageFont.load_default(size=45)
            )
            image.save(self.image)
            image.save(self.scan, resolution=72)

    def mixed_pdf(self):
        import pypdfium2

        path = self.root / "mixed.pdf"
        with (
            closing(pypdfium2.PdfDocument.new()) as pdf,
            closing(pypdfium2.PdfDocument(self.native)) as native,
            closing(pypdfium2.PdfDocument(self.scan)) as scan,
        ):
            pdf.import_pages(native)
            pdf.import_pages(scan)
            pdf.save(path)
        return path

    def test_native_page_bypasses_ocr_and_force_mode_uses_ocr(self):
        backend = RecordingOcr()
        result = convert(self.native, self.root / "native", ocr_backend=backend)
        self.assertEqual(result.status, "success", result.diagnostics)
        self.assertIn("## Page 1\n\nNative PDF text", result.markdown_path.read_text(encoding="utf-8"))
        self.assertEqual(backend.calls, [])
        forced = convert(
            self.native, self.root / "forced", ConversionOptions(ocr_mode="always"), ocr_backend=backend
        )
        self.assertEqual(forced.status, "success", forced.diagnostics)
        self.assertEqual(len(backend.calls), 1)

    def test_mixed_pdf_has_ordered_page_methods(self):
        backend = RecordingOcr()
        result = convert(self.mixed_pdf(), self.root / "mixed", ocr_backend=backend)
        self.assertEqual(result.status, "success", result.diagnostics)
        blocks = json.loads(result.metadata_path.read_bytes())["blocks"]
        self.assertEqual([(block["page"], block["method"]) for block in blocks], [(1, "native"), (2, "ocr")])
        self.assertEqual(blocks[1]["engine_version"], "1")
        self.assertEqual(len(backend.calls), 1)

    def test_scan_and_standalone_image_share_backend(self):
        backend = RecordingOcr()
        options = ConversionOptions(ocr_languages=("eng", "chi_sim"), ocr_timeout=12)
        for source in (self.scan, self.image):
            result = convert(source, self.root / source.suffix[1:], options, ocr_backend=backend)
            self.assertEqual(result.status, "success", result.diagnostics)
            block = json.loads(result.metadata_path.read_bytes())["blocks"][0]
            self.assertEqual(block["method"], "ocr")
            self.assertEqual(block.get("page"), 1 if source == self.scan else None)
        self.assertEqual([(call.languages, call.timeout) for call in backend.calls], [(("eng", "chi_sim"), 12)] * 2)

    def test_ocr_failure_is_partial_only_when_content_survives(self):
        backend = RecordingOcr(fail=True)
        mixed = self.mixed_pdf()
        partial = convert(mixed, self.root / "partial", ocr_backend=backend)
        self.assertEqual(partial.status, "partial")
        metadata = json.loads(partial.metadata_path.read_bytes())
        self.assertEqual(metadata["status"], "partial")
        self.assertEqual(metadata["diagnostics"][0]["location"], {"page": 2})
        markdown = partial.markdown_path.read_text(encoding="utf-8")
        self.assertIn("Native PDF text", markdown)
        self.assertIn("Extraction failed on PDF pages: 2.", markdown)
        failed_target = self.root / "failed"
        failed = convert(self.scan, failed_target, ocr_backend=backend)
        self.assertEqual(failed.status, "failed")
        self.assertFalse(failed_target.exists())

        process = subprocess.run(
            [sys.executable, "-m", "anything_to_markdown", str(mixed), "-o",
             str(self.root / "cli"), "--pdf-dpi", "1200"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(process.returncode, 2, process.stderr)
        self.assertIn("Page 2", process.stderr)

    @unittest.skipUnless(os.environ.get("ATM_TEST_TESSERACT"), "set ATM_TEST_TESSERACT to an executable")
    def test_real_tesseract(self):
        backend = TesseractBackend(os.environ["ATM_TEST_TESSERACT"])
        for source in (self.scan, self.image):
            with self.subTest(source=source):
                result = convert(source, self.root / source.suffix[1:], ocr_backend=backend)
                self.assertEqual(result.status, "success", result.diagnostics)
                self.assertIn("SCANNED PAGE", result.markdown_path.read_text(encoding="utf-8"))
        cli_target = self.root / "real-cli"
        process = subprocess.run(
            [sys.executable, "-m", "anything_to_markdown", str(self.scan), "-o", str(cli_target),
             "--tesseract-executable", backend.executable],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(
            (cli_target / "document.md").read_bytes(),
            (self.root / "pdf" / "document.md").read_bytes(),
        )
