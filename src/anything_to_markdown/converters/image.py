from io import BytesIO

from ..backends import OcrBackend, OcrOptions
from ..models import Block, ConversionError, ConversionOptions, Document, Location, Source


def recognize(
    backend: OcrBackend, png: bytes, options: ConversionOptions, location: Location | None = None
) -> Block:
    result = backend.recognize(png, OcrOptions(options.ocr_languages, options.ocr_timeout))
    return Block("text", result.text, "ocr", location, result.engine, result.engine_version)


def to_png(image) -> bytes:
    from PIL import Image

    with BytesIO() as buffer, image.convert("RGBA") as rgba:
        with Image.new("RGB", rgba.size, "white") as rgb:
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            rgb.save(buffer, format="PNG")
        return buffer.getvalue()


class ImageConverter:
    name = "image"

    def __init__(self, backend: OcrBackend):
        self.backend = backend

    def extract(self, source: Source, context: ConversionOptions) -> Document:
        try:
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise ConversionError("dependency_missing", "Install the [ocr] extra for image conversion.") from exc
        try:
            with Image.open(source.path, formats=("PNG", "JPEG", "BMP", "WEBP", "TIFF")) as image:
                if image.width * image.height > context.max_image_pixels:
                    raise ConversionError("image_limit", "Image exceeds the configured pixel limit.")
                if getattr(image, "n_frames", 1) != 1:
                    raise ConversionError("unsupported_image", "Multi-frame images are unsupported.")
                with ImageOps.exif_transpose(image) as oriented:
                    png = to_png(oriented)
        except Image.DecompressionBombError as exc:
            raise ConversionError("image_limit", str(exc)) from exc
        except (OSError, ValueError, SyntaxError) as exc:
            raise ConversionError("image_failed", f"Could not decode {source.path.name}: {exc}") from exc

        return Document(source, (recognize(self.backend, png, context),))
