from __future__ import annotations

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
    split_page,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}


def list_images(path: Path) -> list[Path]:
    if path.is_file():
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            raise BookgenError(f"Formato de imagen no soportado: {path}")
        return [path]
    if not path.is_dir():
        raise BookgenError(f"No existe el directorio de imágenes: {path}")
    files = [
        item
        for item in path.iterdir()
        if item.is_file() and item.suffix.lower() in IMAGE_EXTENSIONS
    ]
    if not files:
        raise BookgenError(f"No se encontraron imágenes en {path}")
    return sorted(files, key=lambda item: natural_key(item.name))


def import_images(input_path: Path, out_dir: Path, options: ImportOptions) -> Path:
    images = list_images(input_path)
    pages_dir = prepare_output(out_dir, options.force)
    pages: list[dict] = []
    index = 1
    for src in images:
        label = src.stem
        if options.split_vertical:
            parts = split_page(src, pages_dir, index, label)
            pages.extend(parts)
            index += len(parts)
            continue
        width, height = image_size(src)
        file_name = f"pages/{index:04d}.png"
        save_page(src, pages_dir / f"{index:04d}.png", link=options.link)
        pages.append(
            {
                "file": file_name,
                "label": label,
                "width": width,
                "height": height,
            }
        )
        index += 1

    default_id = slugify(options.title or input_path.stem)
    data = build_manifest(
        options=options,
        source={
            "type": "images",
            "uri": str(input_path),
            "split_vertical": options.split_vertical,
        },
        pages=pages,
        default_id=default_id,
    )
    save_manifest(out_dir, data)
    return out_dir / "manifest.json"
