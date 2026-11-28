from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal


Status = Literal["success", "partial", "failed"]


@dataclass(frozen=True)
class ConversionOptions:
    encoding: str = "utf-8-sig"
    ocr_mode: Literal["auto", "always"] = "auto"
    ocr_languages: tuple[str, ...] = ("eng",)
    ocr_timeout: float = 60
    pdf_dpi: int = 300
    max_pdf_pages: int = 1000
    max_image_pixels: int = 25_000_000


@dataclass(frozen=True)
class Source:
    path: Path
    format: str


@dataclass(frozen=True)
class Location:
    page: int | None = None
    start_ms: int | None = None
    end_ms: int | None = None


@dataclass(frozen=True)
class Block:
    kind: str
    content: str
    method: Literal["native", "ocr", "asr"] = "native"
    location: Location | None = None
    engine: str | None = None
    engine_version: str | None = None


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    severity: Literal["warning", "error"] = "warning"
    location: Location | None = None


@dataclass(frozen=True)
class Asset:
    path: PurePosixPath
    content: bytes


@dataclass(frozen=True)
class Document:
    source: Source
    blocks: tuple[Block, ...]
    assets: tuple[Asset, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True)
class ConversionResult:
    status: Status
    markdown_path: Path | None = None
    metadata_path: Path | None = None
    diagnostics: tuple[Diagnostic, ...] = ()


class ConversionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
