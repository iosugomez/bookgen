from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .adapters import import_images, import_pdf
from .adapters.base import ImportOptions
from .adapters.images import list_images
from .config import load_config, save_default_config
from .errors import BookgenError
from .pipeline import build_markdown, render_epub, run_ocr
from .qa import check_epub, check_markdown
from .util import slugify

DEFAULT_CSS = """body {
  font-family: Georgia, "Times New Roman", serif;
  line-height: 1.5;
  text-align: justify;
  hyphens: auto;
}
p { margin: 0.55em 0; text-indent: 0; }
h2 {
  text-align: center;
  font-variant: small-caps;
  letter-spacing: 0.08em;
  margin: 2.2em 0 1.4em;
  page-break-before: always;
}
em { font-style: italic; }
strong { font-weight: bold; }
.footnotes, .footnote { font-size: 0.9em; }
"""


@dataclass
class GenerateOptions:
    source_type: str  # "images" | "pdf"
    source_path: Path
    output_dir: Path
    title: str
    author: str = ""
    subtitle: str = ""
    language: str = "es"
    mode: str = "play"  # "play" | "prose"
    cast: list[str] = field(default_factory=list)
    split_vertical: bool = False
    ocr_language: str = "spa"
    dpi: int = 300
    cover: bool = True
    cover_source: str = "generated"  # "generated" | "first_page"
    overwrite: bool = False


@dataclass
class GenerateResult:
    epub_path: Path
    markdown_path: Path
    package_dir: Path
    warnings: list[str] = field(default_factory=list)


def project_root() -> Path:
    env = os.environ.get("BOOKGEN_PROJECT_DIR")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    candidates = [Path.cwd(), here.parents[2] if len(here.parents) > 2 else here.parent]
    for candidate in candidates:
        if (candidate / "pyproject.toml").exists():
            return candidate
    return Path.cwd()


def cache_root() -> Path:
    env = os.environ.get("BOOKGEN_CACHE_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return Path.home() / ".cache" / "bookgen"


def _source_files(source_type: str, path: Path) -> list[Path]:
    if source_type == "images":
        return list_images(path)
    if source_type == "pdf":
        if not path.is_file():
            raise BookgenError(f"No existe el PDF: {path}")
        return [path]
    raise BookgenError(f"Tipo de origen no soportado: {source_type!r}")


def _fingerprint(files: list[Path], source_type: str, options: GenerateOptions) -> str:
    digest = hashlib.sha1()
    digest.update(source_type.encode())
    digest.update(str(options.dpi).encode())
    digest.update(str(options.split_vertical).encode())
    digest.update(options.ocr_language.encode())
    for file in files:
        stat = file.stat()
        digest.update(
            f"{file.name}:{stat.st_size}:{stat.st_mtime_ns}".encode()
        )
    return digest.hexdigest()


def _parse_cast(options: GenerateOptions) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in options.cast:
        name = item.strip().upper()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def _write_package_config(package: Path, options: GenerateOptions) -> None:
    cast = _parse_cast(options)
    use_first_page_cover = options.cover and options.cover_source == "first_page"
    structure_overrides: dict = {
        "mode": options.mode,
        "cast": cast,
        "act_label": "Acto",
        "front_matter": "front.md",
        "corrections_file": "corrections.tsv",
    }
    if use_first_page_cover:
        structure_overrides["skip_pages"] = [1]
    cover_overrides: dict = {
        "enabled": bool(options.cover),
        "template": "constructivist",
    }
    if use_first_page_cover:
        cover_overrides["image"] = "pages/0001.png"
    ocr_overrides: dict = {
        "language": options.ocr_language or "spa",
        "psm": 4,
    }
    tesseract = os.environ.get("BOOKGEN_TESSERACT")
    if tesseract:
        ocr_overrides["tesseract"] = tesseract
    tessdata = os.environ.get("BOOKGEN_TESSDATA")
    if tessdata:
        ocr_overrides["tessdata"] = tessdata
    lib_path = os.environ.get("BOOKGEN_TESSERACT_LIB")
    if lib_path:
        ocr_overrides["ld_library_path"] = lib_path

    save_default_config(
        package,
        {
            "ocr": ocr_overrides,
            "structure": structure_overrides,
            "render": {
                "toc": True,
                "toc_depth": 2,
                "split_level": 2,
                "title_page": False,
                "css": "style.css",
            },
            "cover": cover_overrides,
        },
    )
    if not (package / "corrections.tsv").exists():
        (package / "corrections.tsv").write_text("", encoding="utf-8")
    if not (package / "style.css").exists():
        (package / "style.css").write_text(DEFAULT_CSS, encoding="utf-8")

    parts = [f"# {options.title}"]
    if options.subtitle:
        parts.append(f"*{options.subtitle}*")
    if options.author:
        parts.append(f"**{options.author}**")
    (package / "front.md").write_text(
        "\n\n".join(parts).rstrip() + "\n", encoding="utf-8"
    )


def generate_book(options: GenerateOptions, progress=None) -> GenerateResult:
    if not options.title.strip():
        raise BookgenError("El título es obligatorio.")
    if options.cover and options.cover_source not in {"generated", "first_page"}:
        raise BookgenError(
            f"Origen de portada no soportado: {options.cover_source!r}"
        )
    source = Path(options.source_path).expanduser()
    if options.source_type == "images":
        if not source.exists():
            raise BookgenError(f"No existe el directorio de imágenes: {source}")
    elif options.source_type == "pdf":
        if not source.is_file():
            raise BookgenError(f"No existe el PDF: {source}")
    else:
        raise BookgenError(f"Tipo de origen no soportado: {options.source_type!r}")

    title = options.title.strip()
    book_id = slugify(title)
    output_dir = Path(options.output_dir).expanduser()
    target_epub = output_dir / f"{book_id}.epub"
    target_md = output_dir / f"{book_id}.md"
    if not options.overwrite:
        for target in (target_epub, target_md):
            if target.exists():
                raise BookgenError(
                    f"Ya existe {target}. Marca 'Sobrescribir si existe' o elige otra carpeta."
                )

    files = _source_files(options.source_type, source)
    fingerprint = _fingerprint(files, options.source_type, options)
    package = cache_root() / f"{book_id}-{fingerprint[:12]}"

    def notify(message: str) -> None:
        if progress:
            progress(message)

    if not (package / "manifest.json").exists():
        if package.exists():
            shutil.rmtree(package)
        package.mkdir(parents=True, exist_ok=True)
        notify("Importando páginas...")
        import_options = ImportOptions(
            title=title,
            author=options.author.strip(),
            subtitle=options.subtitle.strip(),
            language=options.language.strip() or "es",
            book_id=book_id,
            split_vertical=options.split_vertical,
            link=False,
            force=True,
            dpi=options.dpi,
        )
        if options.source_type == "images":
            import_images(source, package, import_options)
        else:
            import_pdf(source, package, import_options)
    else:
        notify("Reutilizando páginas y OCR en caché...")

    _write_package_config(package, options)
    config = load_config(package)

    run_ocr(package, config, progress=notify)
    md_path = build_markdown(package, config, progress=notify)
    epub_path = render_epub(
        package, config, markdown_path=md_path, progress=notify
    )

    warnings = check_markdown(md_path) + check_epub(epub_path)
    if warnings:
        notify(f"Revisión con {len(warnings)} aviso(s); revisa el registro.")
    else:
        notify("Revisión OK: notas y enlaces correctos.")

    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(epub_path, target_epub)
    shutil.copy2(md_path, target_md)
    notify(f"EPUB guardado en: {target_epub}")
    notify(f"Markdown guardado en: {target_md}")
    return GenerateResult(
        epub_path=target_epub,
        markdown_path=target_md,
        package_dir=package,
        warnings=warnings,
    )
