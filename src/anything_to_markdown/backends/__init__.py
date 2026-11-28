from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OcrOptions:
    languages: tuple[str, ...]
    timeout: float


@dataclass(frozen=True)
class OcrResult:
    text: str
    engine: str
    engine_version: str | None = None


class OcrBackend(Protocol):
    def recognize(self, image: bytes, options: OcrOptions) -> OcrResult:
        """Recognize a PNG image. Raise ConversionError for operational failures."""
        ...
