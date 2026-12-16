from __future__ import annotations

import os
import shutil
import statistics
import subprocess
from pathlib import Path

from ..errors import BookgenError
from ..manifest import load_manifest, page_paths


def _tesseract_path(configured: str) -> str:
    if "/" in configured:
        path = Path(configured)
        if not path.exists():
            raise BookgenError(f"No existe el binario de Tesseract: {path}")
        return str(path)
    found = shutil.which(configured)
    if not found:
        raise BookgenError(
            f"No se encontró {configured!r}. Instala Tesseract o indica [ocr].tesseract."
        )
    return found


def _ocr_env(cfg: dict) -> dict[str, str]:
    env = dict(os.environ)
    tessdata = cfg.get("tessdata")
    if tessdata:
        env["TESSDATA_PREFIX"] = str(tessdata)
    ld_path = cfg.get("ld_library_path")
    if ld_path:
        old = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = f"{ld_path}:{old}" if old else str(ld_path)
    return env


def reconstruct_page(image: Path, cfg: dict) -> str:
    tesseract = _tesseract_path(str(cfg.get("tesseract", "tesseract")))
    language = str(cfg.get("language", "spa"))
    psm = str(cfg.get("psm", 4))
    try:
        proc = subprocess.run(
            [tesseract, str(image), "stdout", "-l", language, "--psm", psm, "tsv"],
            capture_output=True,
            text=True,
            env=_ocr_env(cfg),
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()
        raise BookgenError(f"Tesseract falló en {image}: {detail}") from exc

    lines: dict[tuple, dict] = {}
    for row in proc.stdout.splitlines()[1:]:
        parts = row.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        key = (parts[1], parts[2], parts[3], parts[4])
        left, top = int(parts[6]), int(parts[7])
        right = left + int(parts[8])
        bottom = top + int(parts[9])
        entry = lines.setdefault(
            key,
            {
                "words": [],
                "left": left,
                "top": top,
                "right": right,
                "bottom": bottom,
                "height": int(parts[9]),
            },
        )
        entry["words"].append(text)
        entry["left"] = min(entry["left"], left)
        entry["top"] = min(entry["top"], top)
        entry["right"] = max(entry["right"], right)
        entry["bottom"] = max(entry["bottom"], bottom)
        entry["height"] = max(entry["height"], int(parts[9]))

    ordered = sorted(lines.values(), key=lambda item: (item["top"], item["left"]))
    if not ordered:
        return ""
    median_height = statistics.median(item["height"] for item in ordered)
    output: list[str] = []
    previous = None
    for line in ordered:
        if (
            previous is not None
            and line["top"] - previous["bottom"] > median_height * 0.55
        ):
            output.append("")
        output.append(" ".join(line["words"]))
        previous = line
    return "\n".join(output)


def run_ocr(
    package: Path,
    config: dict,
    *,
    force: bool = False,
    progress=None,
) -> list[Path]:
    manifest = load_manifest(package)
    pages = page_paths(package, manifest)
    cfg = config.get("ocr", {})
    skip_pages = {
        int(page) for page in config.get("structure", {}).get("skip_pages", [])
    }
    ocr_dir = package / "ocr"
    ocr_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    for index, image in enumerate(pages, start=1):
        if index in skip_pages:
            continue
        if not image.exists():
            raise BookgenError(f"No existe la página {image}")
        target = ocr_dir / f"{index:04d}.txt"
        if force or not target.exists() or target.stat().st_size == 0:
            message = f"OCR página {index}/{len(pages)}..."
            if progress:
                progress(message)
            else:
                print(f"OCR {index}/{len(pages)} -> {target.name}", flush=True)
            target.write_text(reconstruct_page(image, cfg), encoding="utf-8")
        outputs.append(target)
    return outputs
