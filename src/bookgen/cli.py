from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adapters import import_images, import_pdf
from .adapters.base import ImportOptions
from .config import save_default_config
from .errors import BookgenError
from .manifest import load_manifest
from .pipeline import build_markdown, render_epub, run_ocr
from .qa import run_checks


def _import_options(args: argparse.Namespace) -> ImportOptions:
    title = args.title or Path(args.input).stem
    return ImportOptions(
        title=title,
        author=args.author or "",
        subtitle=args.subtitle or "",
        language=args.language or "es",
        book_id=args.id,
        split_vertical=getattr(args, "split_vertical", False),
        link=getattr(args, "link", False),
        force=getattr(args, "force", False),
        dpi=getattr(args, "dpi", 300),
        first_page=getattr(args, "first_page", None),
        last_page=getattr(args, "last_page", None),
    )


def _cmd_import_images(args: argparse.Namespace) -> int:
    out = Path(args.out)
    path = import_images(Path(args.input), out, _import_options(args))
    if not (out / "book.toml").exists():
        save_default_config(out)
    print(f"Manifest: {path}")
    return 0


def _cmd_import_pdf(args: argparse.Namespace) -> int:
    out = Path(args.out)
    path = import_pdf(Path(args.input), out, _import_options(args))
    if not (out / "book.toml").exists():
        save_default_config(out)
    print(f"Manifest: {path}")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    package = Path(args.package)
    package.mkdir(parents=True, exist_ok=True)
    config = package / "book.toml"
    if config.exists() and not args.force:
        raise BookgenError(f"Config already exists: {config}. Use --force to regenerate it.")
    save_default_config(
        package,
        {
            "structure": {"mode": args.mode},
            "cover": {"enabled": True, "template": "constructivist"},
        },
    )
    print(f"Config: {config}")
    return 0


def _cmd_ocr(args: argparse.Namespace) -> int:
    package = Path(args.package)
    config = load_config(package)
    run_ocr(package, config, force=args.force)
    return 0


def _cmd_markdown(args: argparse.Namespace) -> int:
    package = Path(args.package)
    config = load_config(package)
    build_markdown(package, config, force=args.force)
    return 0


def _cmd_epub(args: argparse.Namespace) -> int:
    package = Path(args.package)
    config = load_config(package)
    render_epub(package, config, force=args.force)
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    package = Path(args.package)
    config = load_config(package)
    load_manifest(package)
    if not args.skip_ocr:
        run_ocr(package, config, force=args.force)
    md_path = build_markdown(package, config, force=args.force)
    render_epub(package, config, markdown_path=md_path, force=args.force)
    ok = run_checks(package)
    return 0 if ok else 1


def _cmd_check(args: argparse.Namespace) -> int:
    package = Path(args.package)
    return 0 if run_checks(package) else 1


def _cmd_gui(args: argparse.Namespace) -> int:
    del args
    from .gui import main as gui_main

    return gui_main()


def _cmd_info(args: argparse.Namespace) -> int:
    package = Path(args.package)
    manifest = load_manifest(package, check_files=False)
    print(f"id: {manifest['id']}")
    print(f"title: {manifest['title']}")
    if manifest.get("subtitle"):
        print(f"subtitle: {manifest['subtitle']}")
    if manifest.get("author"):
        print(f"author: {manifest['author']}")
    print(f"language: {manifest.get('language', '')}")
    print(f"pages: {len(manifest['pages'])}")
    source = manifest.get("source") or {}
    if source:
        print(f"source: {source.get('type', '')} {source.get('uri', '')}".rstrip())
    return 0


def load_config(package: Path) -> dict:
    from .config import load_config as _load_config

    return _load_config(package)


def add_common_import_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("input", help="Image directory or PDF file")
    parser.add_argument("--out", required=True, help="Output package directory")
    parser.add_argument("--title", help="Book title")
    parser.add_argument("--author", default="", help="Author")
    parser.add_argument("--subtitle", default="", help="Subtitle")
    parser.add_argument("--language", default="es", help="Language code (es, en, ...)")
    parser.add_argument("--id", help="Book identifier/slug")
    parser.add_argument("--link", action="store_true", help="Link PNG images instead of copying them")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing package")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bookgen",
        description="Convert scanned images or PDFs into Markdown and text EPUB files. Fully generated with AI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create an initial book.toml in a package")
    p_init.add_argument("package")
    p_init.add_argument("--mode", choices=["play", "prose"], default="play")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=_cmd_init)

    p_import = sub.add_parser("import", help="Create a package from images or PDF")
    import_sub = p_import.add_subparsers(dest="import_kind", required=True)
    p_images = import_sub.add_parser("images", help="Import images")
    add_common_import_args(p_images)
    p_images.add_argument(
        "--split-vertical",
        action="store_true",
        help="Split each image in half (sheets with two pages)",
    )
    p_images.set_defaults(func=_cmd_import_images)

    p_pdf = import_sub.add_parser("pdf", help="Import a PDF by rasterizing it")
    add_common_import_args(p_pdf)
    p_pdf.add_argument("--dpi", type=int, default=300)
    p_pdf.add_argument("--first-page", type=int)
    p_pdf.add_argument("--last-page", type=int)
    p_pdf.set_defaults(func=_cmd_import_pdf)

    p_ocr = sub.add_parser("ocr", help="Run OCR on the package pages")
    p_ocr.add_argument("package")
    p_ocr.add_argument("--force", action="store_true")
    p_ocr.set_defaults(func=_cmd_ocr)

    p_md = sub.add_parser("markdown", help="Rebuild the Markdown")
    p_md.add_argument("package")
    p_md.add_argument("--force", action="store_true")
    p_md.set_defaults(func=_cmd_markdown)

    p_epub = sub.add_parser("epub", help="Generate the EPUB")
    p_epub.add_argument("package")
    p_epub.add_argument("--force", action="store_true")
    p_epub.set_defaults(func=_cmd_epub)

    p_build = sub.add_parser("build", help="OCR + Markdown + EPUB + review")
    p_build.add_argument("package")
    p_build.add_argument("--force", action="store_true", help="Regenerate OCR as well")
    p_build.add_argument("--skip-ocr", action="store_true")
    p_build.set_defaults(func=_cmd_build)

    p_check = sub.add_parser("check", help="Check EPUB notes, XML, and links")
    p_check.add_argument("package")
    p_check.set_defaults(func=_cmd_check)

    p_info = sub.add_parser("info", help="Show manifest data")
    p_info.add_argument("package")
    p_info.set_defaults(func=_cmd_info)

    p_gui = sub.add_parser("gui", help="Open the graphical interface")
    p_gui.set_defaults(func=_cmd_gui)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BookgenError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
