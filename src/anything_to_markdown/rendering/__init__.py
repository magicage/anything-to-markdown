import json
import re
from dataclasses import asdict

from ..models import Document, Status


INLINE_MARKUP = re.compile(r"([\\`*_\[\]<>~&|])")
LINE_MARKUP = re.compile(r"^( {0,3})([#>+\-=]|[0-9]{1,9}[.)])", re.MULTILINE)
INDENTED_LINE = re.compile(r"^( {4}| {0,3}\t)", re.MULTILINE)


def render_markdown(document: Document) -> str:
    rendered = []
    for block in document.blocks:
        if block.location is not None and block.location.page is not None:
            rendered.append(f"## Page {block.location.page}")
        if block.kind == "markdown":
            rendered.append(block.content)
        else:
            content = block.content.replace("\r\n", "\n").replace("\r", "\n")
            content = INLINE_MARKUP.sub(r"\\\1", content)
            content = LINE_MARKUP.sub(lambda match: match[0][:-1] + "\\" + match[0][-1], content)
            content = INDENTED_LINE.sub(
                lambda match: match[0].replace(" ", "&#32;").replace("\t", "&#9;"), content
            )
            rendered.append(content)
    failed_pages = sorted({
        item.location.page
        for item in document.diagnostics
        if item.severity == "error" and item.location is not None and item.location.page is not None
    })
    if failed_pages:
        rendered.append("> Extraction failed on PDF pages: " + ", ".join(map(str, failed_pages)) + ".")
    return "\n\n".join(rendered)


def render_metadata(document: Document, converter_name: str, status: Status) -> str:
    blocks = []
    for block in document.blocks:
        entry = {"kind": block.kind, "method": block.method}
        if block.engine is not None:
            entry["engine"] = block.engine
        if block.engine_version is not None:
            entry["engine_version"] = block.engine_version
        if block.location is not None:
            entry.update({key: value for key, value in asdict(block.location).items() if value is not None})
        blocks.append(entry)

    diagnostics = []
    for diagnostic in document.diagnostics:
        entry = asdict(diagnostic)
        location = entry.pop("location")
        if location is not None:
            entry["location"] = {key: value for key, value in location.items() if value is not None}
        diagnostics.append(entry)

    metadata = {
        "schema_version": 1,
        "source": {"name": document.source.path.name, "format": document.source.format},
        "converter": converter_name,
        "status": status,
        "blocks": blocks,
        "diagnostics": diagnostics,
        "assets": [asset.path.as_posix() for asset in document.assets],
    }
    return json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"
