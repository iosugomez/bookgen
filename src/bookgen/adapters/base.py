from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from ..errors import BookgenError
from ..manifest import new_manifest


@dataclass
class ImportOptions:
    title: str
    author: str = ""
    subtitle: str = ""
    language: str = "es"
    book_id: str | None = None
    split_vertical: bool = False
    link: bool = False
    force: bool = False
    dpi: int = 300
    first_page: int | None = None
    last_page: int | None = None


def prepare_output(out_dir: Path, force: bool) -> Path:
    manifest = out_dir / "manifest.json"
    if manifest.exists() and not force:
        raise BookgenError(
            f"Manifest already exists: {manifest}. Use --force to reimport the book."
        )
    pages = out_dir / "pages"
    if pages.exists() and force:
        shutil.rmtree(pages)
    pages.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    return pages


def image_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size


def save_page(src: Path, dst: Path, *, link: bool) -> None:
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    if link and src.suffix.lower() == ".png":
        dst.symlink_to(
            Path(__import__("os").path.relpath(src.resolve(), dst.parent))
        )
        return
    if src.suffix.lower() == ".png":
        shutil.copy2(src, dst)
        return
    with Image.open(src) as im:
        im.save(dst, format="PNG")


def split_page(src: Path, pages_dir: Path, index: int, label: str) -> list[dict]:
    with Image.open(src) as im:
        width, height = im.size
        middle = width // 2
        halves = [
            ("a", im.crop((0, 0, middle, height))),
            ("b", im.crop((middle, 0, width, height))),
        ]
        result = []
        for half, crop in halves:
            file_name = f"pages/{index:04d}.png"
            crop.save(pages_dir / f"{index:04d}.png", format="PNG")
            result.append(
                {
                    "file": file_name,
                    "label": f"{label}{half}",
                    "width": crop.width,
                    "height": crop.height,
                }
            )
            index += 1
        return result


def build_manifest(
    *,
    options: ImportOptions,
    source: dict,
    pages: list[dict],
    default_id: str,
) -> dict:
    book_id = options.book_id or default_id
    data = new_manifest(
        book_id=book_id,
        title=options.title,
        author=options.author,
        subtitle=options.subtitle,
        language=options.language,
        source=source,
    )
    data["pages"] = pages
    return data
