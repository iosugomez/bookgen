from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .errors import BookgenError


def _color(value: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    value = str(value or "").strip()
    if not value:
        return fallback
    value = value.lstrip("#")
    if len(value) != 6:
        raise BookgenError(f"Color inválido: {value!r}")
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise BookgenError(f"Color inválido: {value!r}") from exc


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError as exc:
        raise BookgenError(f"No se pudo cargar la fuente {path}: {exc}") from exc


def _fit_font(text: str, path: str, size: int, max_width: int, min_size: int = 24) -> ImageFont.FreeTypeFont:
    current = size
    while current > min_size:
        font = _font(path, current)
        box = font.getbbox(text)
        if box[2] - box[0] <= max_width:
            return font
        current -= 4
    return _font(path, min_size)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        box = font.getbbox(candidate)
        if box[2] - box[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _centered(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, y: int, fill: tuple[int, int, int], width: int) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(((width - (box[2] - box[0])) / 2, y), text, font=font, fill=fill)


def make_cover(package: Path, manifest: dict, config: dict, out_path: Path) -> Path | None:
    del package
    cfg = config.get("cover", {})
    if not cfg.get("enabled", True):
        return None
    template = str(cfg.get("template", "constructivist"))
    if template == "none":
        return None
    if template not in {"constructivist", "plain"}:
        raise BookgenError(f"Plantilla de portada desconocida: {template!r}")

    width = int(cfg.get("width", 1600))
    height = int(cfg.get("height", 2400))
    scale_x = width / 1600
    scale_y = height / 2400

    background = _color(cfg.get("background", "#efe9dc"), (239, 233, 220))
    accent = _color(cfg.get("accent", "#c41e23"), (196, 30, 35))
    ink = _color(cfg.get("ink", "#141414"), (20, 20, 20))

    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)

    if template == "constructivist":
        draw.rectangle([0, 0, width, max(1, int(24 * scale_y))], fill=accent)
        draw.ellipse(
            [
                int(width / 2 - 430 * scale_x),
                int(430 * scale_y),
                int(width / 2 + 430 * scale_x),
                int(1290 * scale_y),
            ],
            fill=accent,
        )
        draw.rectangle(
            [
                int(width / 2 - 410 * scale_x),
                int(1180 * scale_y),
                int(width / 2 + 410 * scale_x),
                int(1215 * scale_y),
            ],
            fill=ink,
        )
        draw.rectangle(
            [
                int(200 * scale_x),
                int(1980 * scale_y),
                int(width - 200 * scale_x),
                int(1984 * scale_y),
            ],
            fill=ink,
        )
        draw.rectangle(
            [0, height - max(1, int(24 * scale_y)), width, height],
            fill=accent,
        )

    serif_path = str(cfg.get("serif_font", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"))
    sans_bold_path = str(cfg.get("sans_bold_font", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
    sans_path = str(cfg.get("sans_font", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))

    margin = int(120 * scale_x)
    max_text_width = width - 2 * margin
    title = str(cfg.get("title_override") or manifest.get("title", "")).upper()
    title_font = _fit_font(title, serif_path, int(cfg.get("title_size", 250)), max_text_width)
    title_y = int(740 * scale_y) if template == "constructivist" else int(520 * scale_y)
    _centered(draw, title, title_font, title_y, ink, width)

    author = str(cfg.get("author_override") or manifest.get("author", "")).upper()
    author_y = int(1560 * scale_y) if template == "constructivist" else int(1000 * scale_y)
    author_font = _fit_font(author, sans_bold_path, int(cfg.get("author_size", 62)), max_text_width)
    _centered(draw, author, author_font, author_y, ink, width)

    subtitle_lines = cfg.get("subtitle_lines")
    if subtitle_lines is None:
        subtitle = str(cfg.get("subtitle_override") or manifest.get("subtitle", ""))
        body_font = _font(sans_path, int(cfg.get("body_size", 40)))
        subtitle_lines = _wrap(subtitle, body_font, max_text_width)
    else:
        subtitle_lines = [str(line) for line in subtitle_lines]
        body_font = _font(sans_path, int(cfg.get("body_size", 40)))

    y = author_y + int(cfg.get("subtitle_gap", 120) * scale_y)
    line_height = int(cfg.get("subtitle_line_height", 60) * scale_y)
    for line in subtitle_lines:
        if line:
            _centered(draw, line, body_font, y, ink, width)
        y += line_height

    footer = str(cfg.get("footer", ""))
    if footer:
        footer_font = _font(sans_path, int(cfg.get("small_size", 32)))
        _centered(draw, footer, footer_font, int(2030 * scale_y), ink, width)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="JPEG", quality=int(cfg.get("quality", 92)))
    return out_path
