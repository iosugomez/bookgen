from __future__ import annotations

import tomllib
from pathlib import Path

from .errors import BookgenError


def load_config(package: Path) -> dict:
    path = package / "book.toml"
    if not path.exists():
        raise BookgenError(
            f"File does not exist: {path}. Create a book.toml with the book configuration."
        )
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise BookgenError(f"Invalid book.toml: {exc}") from exc


def save_default_config(package: Path, overrides: dict | None = None) -> Path:
    data = {
        "ocr": {"tesseract": "tesseract", "language": "spa", "psm": 4},
        "structure": {"mode": "play"},
        "render": {"toc": True, "toc_depth": 2, "split_level": 2},
        "cover": {"enabled": True, "template": "constructivist"},
    }
    if overrides:
        for section, values in overrides.items():
            data.setdefault(section, {}).update(values)
    lines = []
    for section, values in data.items():
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{key} = {_toml_value(value)}")
        lines.append("")
    path = package / "book.toml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    raise BookgenError(f"Unsupported TOML value: {value!r}")
