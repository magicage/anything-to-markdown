import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from anything_to_markdown import ConversionOptions, convert


class ConversionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def cli(self, source, target, *options):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        return subprocess.run(
            [sys.executable, "-m", "anything_to_markdown", str(source), "-o", str(target), *options],
            capture_output=True,
            encoding="utf-8",
            env=env,
            check=False,
        )

    def test_cli_and_api_produce_identical_artifacts(self):
        fixtures = (
            ("示例.TXT", "# 标题\r\n*文字*\r\n", "\\# 标题\n\\*文字\\*\n", "text"),
            ("notes.markdown", "# 标题\r\n*文字*\r\n", "# 标题\r\n*文字*\r\n", "markdown"),
        )
        for index, (name, source_text, expected, kind) in enumerate(fixtures):
            with self.subTest(name=name):
                source = self.root / name
                source.write_bytes(source_text.encode("utf-8-sig"))
                api_target = self.root / f"api-{index}"
                cli_target = self.root / f"cli-{index}"
                result = convert(source, api_target)
                process = self.cli(source, cli_target)

                self.assertEqual(result.status, "success", result.diagnostics)
                self.assertEqual(process.returncode, 0, process.stderr)
                for artifact in ("document.md", "metadata.json"):
                    self.assertEqual(
                        (api_target / artifact).read_bytes(), (cli_target / artifact).read_bytes()
                    )
                self.assertEqual(result.markdown_path.read_bytes(), expected.encode("utf-8"))
                metadata = json.loads(result.metadata_path.read_bytes())
                self.assertEqual(metadata["source"], {"name": name, "format": kind})
                self.assertEqual(metadata["blocks"], [{"kind": kind, "method": "native"}])
                self.assertEqual(metadata["status"], "success")

    def test_decode_failure_and_encoding_override(self):
        source = self.root / "notes.txt"
        source.write_bytes("café".encode("cp1252"))
        target = self.root / "result"
        result = convert(source, target)
        self.assertEqual(result.diagnostics[0].code, "decode_error")
        process = self.cli(source, target)
        self.assertEqual(process.returncode, 1)
        self.assertIn("decode_error", process.stderr)
        self.assertFalse(target.exists())
        result = convert(source, target, ConversionOptions(encoding="cp1252"))
        self.assertEqual(result.markdown_path.read_text(encoding="utf-8"), "café")

    def test_existing_directory_is_preserved(self):
        source = self.root / "notes.md"
        source.write_text("hello", encoding="utf-8")
        target = self.root / "result"
        target.mkdir()
        process = self.cli(source, target)
        self.assertEqual(process.returncode, 1)
        self.assertIn("output_conflict", process.stderr)
        self.assertEqual(list(target.iterdir()), [])

    def test_binary_signature_takes_precedence_over_extension(self):
        source = self.root / "document.txt"
        source.write_bytes(b"GIF89a")
        target = self.root / "result"
        result = convert(source, target)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.diagnostics[0].code, "unsupported_format")
        self.assertFalse(target.exists())
