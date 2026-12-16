from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from ..errors import BookgenError
from ..manifest import save_manifest
from ..util import natural_key, slugify
from .base import (
    ImportOptions,
    build_manifest,
    image_size,
    prepare_output,
    save_page,
)


def _pdftoppm() -> str:
    import os

    return os.environ.get("PDFTOPPM", "pdftoppm")


def import_pdf(input_path: Path, out_dir: Path, options: ImportOptions) -> Path:
    if not input_path.is_file():
        raise BookgenError(f"PDF file does not exist: {input_path}")
    if options.dpi <= 0:
        raise BookgenError("--dpi must be greater than zero")

    pages_dir = prepare_output(out_dir, options.force)
    with tempfile.TemporaryDirectory(prefix="bookgen-pdf-") as tmp:
        prefix = Path(tmp) / "page"
        cmd = [
            _pdftoppm(),
            "-r",
            str(options.dpi),
            "-png",
        ]
        if options.first_page is not None:
            cmd.extend(["-f", str(options.first_page)])
        if options.last_page is not None:
            cmd.extend(["-l", str(options.last_page)])
        cmd.extend([str(input_path), str(prefix)])
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except FileNotFoundError as exc:
            raise BookgenError(
                "Could not find pdftoppm. Install poppler-utils or set PDFTOPPM."
            ) from exc
        except subprocess.CalledProcessError as exc:
            raise BookgenError(f"pdftoppm failed: {exc.stderr.strip()}") from exc

        rendered = sorted(
            Path(tmp).glob("page-*.png"), key=lambda item: natural_key(item.name)
        )
        if not rendered:
            raise BookgenError("pdftoppm generated no pages")

        pages: list[dict] = []
        for index, src in enumerate(rendered, start=1):
            width, height = image_size(src)
            file_name = f"pages/{index:04d}.png"
            save_page(src, pages_dir / f"{index:04d}.png", link=options.link)
            pages.append(
                {
                    "file": file_name,
                    "label": f"pdf-{index:04d}",
                    "width": width,
                    "height": height,
                }
            )

    default_id = slugify(options.title or input_path.stem)
    data = build_manifest(
        options=options,
        source={
            "type": "pdf",
            "uri": str(input_path),
            "dpi": options.dpi,
        },
        pages=pages,
        default_id=default_id,
    )
    save_manifest(out_dir, data)
    return out_dir / "manifest.json"
