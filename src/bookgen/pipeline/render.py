from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from ..covers import make_cover
from ..errors import BookgenError
from ..manifest import load_manifest
from .structure import build_markdown


def _pandoc_path(configured: str) -> str:
    if "/" in configured:
        path = Path(configured)
        if not path.exists():
            raise BookgenError(f"Pandoc does not exist at {path}")
        return str(path)
    found = shutil.which(configured)
    if not found:
        raise BookgenError(
            f"Could not find {configured!r}. Install Pandoc or set [render].pandoc."
        )
    return found


def render_epub(
    package: Path,
    config: dict,
    *,
    markdown_path: Path | None = None,
    force: bool = False,
    progress=None,
) -> Path:
    del force
    manifest = load_manifest(package, check_files=False)
    cfg = config.get("render", {})
    if progress:
        progress("Generating EPUB with Pandoc...")
    if markdown_path is None:
        markdown_path = package / "build" / f"{manifest['id']}.md"
    if not markdown_path.exists():
        markdown_path = build_markdown(package, config)

    build_dir = package / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    out_path = build_dir / f"{manifest['id']}.epub"

    cmd = [
        _pandoc_path(str(cfg.get("pandoc", "pandoc"))),
        str(markdown_path),
        "-o",
        str(out_path),
        "--metadata",
        f"title={manifest['title']}",
        "--metadata",
        f"lang={manifest.get('language', 'es')}",
    ]
    if manifest.get("author"):
        cmd += ["--metadata", f"author={manifest['author']}"]
    if manifest.get("subtitle"):
        cmd += ["--metadata", f"subtitle={manifest['subtitle']}"]
    if cfg.get("toc", True):
        cmd += ["--toc", "--toc-depth", str(cfg.get("toc_depth", 2))]
    if cfg.get("split_level") is not None:
        cmd += ["--split-level", str(cfg.get("split_level", 2))]
    if not cfg.get("title_page", False):
        cmd.append("--epub-title-page=false")

    cover_cfg = config.get("cover", {})
    cover_path: Path | None = None
    configured_cover = cover_cfg.get("image")
    if configured_cover:
        candidate = package / str(configured_cover)
        if candidate.exists():
            cover_path = candidate
    if cover_path is None and cover_cfg.get("enabled", True):
        cover_path = make_cover(package, manifest, config, build_dir / "cover.jpg")
    if cover_path is not None:
        cmd += ["--epub-cover-image", str(cover_path)]

    css = cfg.get("css")
    if css:
        css_path = package / str(css)
        if css_path.exists():
            cmd += ["--css", str(css_path)]

    env = dict(os.environ)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    except FileNotFoundError as exc:
        raise BookgenError("Could not find Pandoc") from exc
    if proc.returncode != 0:
        raise BookgenError(f"Pandoc failed: {proc.stderr.strip()}")
    message = f"EPUB: {out_path} ({out_path.stat().st_size} bytes)"
    print(message)
    if progress:
        progress(message)
    return out_path
