from pathlib import Path

from .models import ConversionError


EXTENSIONS = {
    ".txt": "text", ".md": "markdown", ".markdown": "markdown",
    ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".bmp": "image", ".webp": "image", ".tif": "image", ".tiff": "image",
}
BINARY_SIGNATURES = {
    b"%PDF-": "pdf",
    b"\x89PNG\r\n\x1a\n": "image",
    b"\xff\xd8\xff": "image",
    b"II*\x00": "image",
    b"MM\x00*": "image",
    b"GIF87a": "gif",
    b"GIF89a": "gif",
    b"PK\x03\x04": "zip",
}


def detect_format(path: Path) -> str:
    with path.open("rb") as stream:
        header = stream.read(1024)
    for signature, format_name in BINARY_SIGNATURES.items():
        if header.startswith(signature):
            return format_name
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image"
    if header[:2] == b"BM" and header[14:18] in (b"(\x00\x00\x00", b"l\x00\x00\x00", b"|\x00\x00\x00"):
        return "image"
    format_name = EXTENSIONS.get(path.suffix.lower())
    if format_name is None:
        raise ConversionError(
            "unsupported_format", f"Unsupported file extension: {path.suffix or '(none)'}"
        )
    return format_name
