from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import BookgenError

SCHEMA_VERSION = 1
MANIFEST_NAME = "manifest.json"


def manifest_path(package: Path) -> Path:
    return package / MANIFEST_NAME


def load_manifest(package: Path, *, check_files: bool = True) -> dict[str, Any]:
    path = manifest_path(package)
    if not path.exists():
        raise BookgenError(f"No existe {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BookgenError(f"manifest.json inválido: {exc}") from exc
    validate_manifest(data, check_files=package if check_files else None)
    return data


def save_manifest(package: Path, data: dict[str, Any]) -> Path:
    validate_manifest(data)
    path = manifest_path(package)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def new_manifest(
    *,
    book_id: str,
    title: str,
    author: str = "",
    subtitle: str = "",
    language: str = "es",
    source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "id": book_id,
        "title": title,
        "subtitle": subtitle,
        "author": author,
        "language": language,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source or {},
        "pages": [],
    }


def validate_manifest(data: dict[str, Any], *, check_files: Path | None = None) -> None:
    if not isinstance(data, dict):
        raise BookgenError("manifest.json debe ser un objeto")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise BookgenError(
            f"schema_version no soportada: {data.get('schema_version')!r}"
        )
    for key in ("id", "title", "language", "pages"):
        if key not in data:
            raise BookgenError(f"Falta el campo obligatorio {key!r}")
    if not isinstance(data["pages"], list) or not data["pages"]:
        raise BookgenError("El manifiesto no contiene páginas")

    seen: set[str] = set()
    for index, page in enumerate(data["pages"], start=1):
        if not isinstance(page, dict):
            raise BookgenError(f"La página {index} no es un objeto")
        file_name = page.get("file")
        if not file_name:
            raise BookgenError(f"La página {index} no tiene 'file'")
        if file_name in seen:
            raise BookgenError(f"Página duplicada en el manifiesto: {file_name}")
        seen.add(file_name)
        if check_files is not None:
            path = check_files / file_name
            if not path.exists():
                raise BookgenError(f"No existe la página {path}")


def page_paths(package: Path, data: dict[str, Any]) -> list[Path]:
    return [package / page["file"] for page in data["pages"]]


def page_labels(data: dict[str, Any]) -> list[str]:
    return [str(page.get("label") or Path(page["file"]).stem) for page in data["pages"]]
