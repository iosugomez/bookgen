from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .manifest import load_manifest


def check_markdown(md_path: Path) -> list[str]:
    issues: list[str] = []
    text = md_path.read_text(encoding="utf-8")
    defs = set(re.findall(r"^\[\^([^\]]+)\]:", text, re.M))
    refs = set(re.findall(r"\[\^([^\]]+)\](?!:)", text))
    for key in sorted(refs - defs):
        issues.append(f"Footnote referenced without definition: {key}")
    for key in sorted(defs - refs):
        issues.append(f"Footnote defined without reference: {key}")
    if "[^" in text and not defs and not refs:
        issues.append("Unprocessed literal footnote markers found")
    return issues


def check_epub(epub_path: Path) -> list[str]:
    issues: list[str] = []
    if not epub_path.exists():
        return [f"File does not exist: {epub_path}"]
    try:
        archive = zipfile.ZipFile(epub_path)
    except zipfile.BadZipFile as exc:
        return [f"EPUB is not a valid ZIP: {exc}"]

    names = set(archive.namelist())
    if "mimetype" not in names:
        issues.append("Missing mimetype")
    elif archive.read("mimetype") != b"application/epub+zip":
        issues.append("Incorrect mimetype")

    documents: dict[str, str] = {}
    for name in archive.namelist():
        if name.endswith((".xhtml", ".html", ".opf", ".ncx", ".xml")):
            raw = archive.read(name).decode("utf-8", errors="replace")
            documents[name] = raw
            try:
                ET.fromstring(raw)
            except ET.ParseError as exc:
                issues.append(f"Invalid XML in {name}: {exc}")

    ids_by_file: dict[str, set[str]] = {}
    for name, raw in documents.items():
        ids_by_file[name] = set(re.findall(r'\bid="([^"]+)"', raw))

    for name, raw in documents.items():
        if not name.endswith((".xhtml", ".html")):
            continue
        base_dir = posixpath.dirname(name)
        for href in re.findall(r'href="([^"]+)"', raw):
            if href.startswith(("http://", "https://", "mailto:")):
                continue
            file_part, _, fragment = href.partition("#")
            if not file_part:
                target = name
            else:
                target = posixpath.normpath(posixpath.join(base_dir, file_part))
            if target not in names and not target.startswith("EPUB/"):
                candidate = posixpath.normpath(posixpath.join("EPUB", target))
                if candidate in names:
                    target = candidate
            if target not in names:
                issues.append(f"Broken link in {name}: {href}")
                continue
            if fragment and fragment not in ids_by_file.get(target, set()):
                issues.append(f"Missing anchor in {name}: {href}")

    text = " ".join(
        re.sub(r"<[^>]+>", " ", raw)
        for name, raw in documents.items()
        if name.endswith((".xhtml", ".html"))
    )
    if "[^" in text:
        issues.append("The EPUB contains unprocessed [^...] markers")
    return issues


def run_checks(package: Path) -> bool:
    manifest = load_manifest(package, check_files=False)
    build_dir = package / "build"
    md_path = build_dir / f"{manifest['id']}.md"
    epub_path = build_dir / f"{manifest['id']}.epub"
    issues: list[str] = []
    if md_path.exists():
        issues.extend(check_markdown(md_path))
    else:
        issues.append(f"Missing {md_path}")
    issues.extend(check_epub(epub_path))
    if issues:
        print("Review found warnings:")
        for issue in issues:
            print(f"  - {issue}")
        return False
    print("Review OK: notes, XML, and internal links are valid.")
    return True
