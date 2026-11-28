from pathlib import Path
from tempfile import TemporaryDirectory

from .models import Asset, ConversionError


def ensure_available(target: Path) -> None:
    if target.is_symlink() or target.exists():
        raise ConversionError("output_conflict", f"Output directory already exists: {target}")


def publish(target: Path, markdown: str, metadata: str, assets: tuple[Asset, ...]) -> None:
    ensure_available(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".atm-", dir=target.parent) as workspace:
        staged = Path(workspace) / "result"
        staged.mkdir()
        (staged / "document.md").write_bytes(markdown.encode("utf-8"))
        (staged / "metadata.json").write_bytes(metadata.encode("utf-8"))

        for asset in assets:
            assets_dir = staged / "assets"
            destination = assets_dir.joinpath(*asset.path.parts[1:]).resolve()
            if (
                asset.path.parts[:1] != ("assets",)
                or ".." in asset.path.parts
                or not destination.is_relative_to(assets_dir)
                or destination == assets_dir
            ):
                raise ConversionError("invalid_asset_path", f"Invalid asset path: {asset.path}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(asset.content)

        ensure_available(target)
        try:
            staged.rename(target)
        except OSError:
            ensure_available(target)
            raise
