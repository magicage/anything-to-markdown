import re
import subprocess
from dataclasses import dataclass

from ..models import ConversionError
from . import OcrOptions, OcrResult


@dataclass(frozen=True)
class TesseractBackend:
    executable: str = "tesseract"

    def recognize(self, image: bytes, options: OcrOptions) -> OcrResult:
        if not options.languages or not all(
            re.fullmatch(r"[A-Za-z0-9_]+", language) for language in options.languages
        ):
            raise ConversionError("invalid_ocr_language", "Expected Tesseract language codes such as eng or chi_sim.")
        try:
            completed = subprocess.run(
                [self.executable, "stdin", "stdout", "-l", "+".join(options.languages)],
                input=image, capture_output=True, timeout=options.timeout, check=False,
            )
        except FileNotFoundError as exc:
            raise ConversionError(
                "dependency_missing",
                "Tesseract was not found. Add it to PATH or use --tesseract-executable.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("ocr_timeout", f"Tesseract exceeded {options.timeout:g} seconds.") from exc
        except OSError as exc:
            raise ConversionError("ocr_failed", f"Could not run Tesseract: {exc}") from exc

        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        if completed.returncode or "Failed loading language" in stderr:
            raise ConversionError("ocr_failed", stderr or f"Tesseract exited with {completed.returncode}.")
        try:
            return OcrResult(completed.stdout.decode("utf-8").strip(), "tesseract")
        except UnicodeError as exc:
            raise ConversionError("ocr_failed", "Tesseract output was not UTF-8.") from exc
