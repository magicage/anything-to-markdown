import re

from ..models import Block, ConversionError, ConversionOptions, Document, Source


INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class TextConverter:
    name = "text"

    def extract(self, source: Source, context: ConversionOptions) -> Document:
        try:
            content = source.path.read_bytes().decode(context.encoding)
        except LookupError as exc:
            raise ConversionError("unknown_encoding", f"Unknown encoding: {context.encoding}") from exc
        except (UnicodeError, TypeError) as exc:
            raise ConversionError(
                "decode_error", f"Cannot decode {source.path.name} using {context.encoding}: {exc}"
            ) from exc
        if INVALID_TEXT.search(content):
            raise ConversionError(
                "invalid_text", f"Decoded file contains binary control characters: {source.path.name}"
            )
        kind = "markdown" if source.format == "markdown" else "text"
        return Document(source, (Block(kind, content),))
