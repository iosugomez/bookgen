from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from ..errors import BookgenError
from ..manifest import load_manifest

TERMINAL_RE = re.compile(r"[.!?…:»\"'”’)\]]$")
SYMBOLS_RE = re.compile(r"^[^\wÁÉÍÓÚÜÑáéíóúüñ¿¡]+$")


@dataclass
class Para:
    kind: str  # text | stage | speaker | act | heading
    text: str


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value.upper())
    value = "".join(c for c in value if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z ]+", " ", value).strip()


def uppercase_ratio(value: str) -> float:
    letters = [c for c in value if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isupper()) / len(letters)


class StructureRules:
    def __init__(self, cfg: dict) -> None:
        self.cfg = cfg
        self.mode = str(cfg.get("mode", "play"))
        self.cast = [str(item) for item in cfg.get("cast", [])]
        self.cast_norm = [norm(item) for item in self.cast]
        self.case_ratio = float(cfg.get("case_ratio", 0.75))
        self.speaker_max_len = int(cfg.get("speaker_max_len", 45))
        self.stage_min_len = int(cfg.get("stage_min_len", 25))
        self.act_label = str(cfg.get("act_label", "Acto"))
        self.act_names = [str(item) for item in cfg.get("act_names", [])]
        self.act_max_len = int(cfg.get("act_max_len", 20))
        self.note_position = float(cfg.get("note_position", 0.55))
        self.note_hints = [str(item) for item in cfg.get("note_hints", ["del T.", "N. del"])]
        self.act_re = re.compile(str(cfg.get("act_pattern", r"^ACTO\b.{0,10}$")), re.IGNORECASE)
        self.note_re = re.compile(str(cfg.get("note_pattern", r"^\((\d{1,3})\)\s*")))
        self.page_re = re.compile(str(cfg.get("page_number_pattern", r"^\d{1,3}\s*[.,/|]*$")))
        self.header_res = [
            re.compile(str(pattern), re.IGNORECASE)
            for pattern in cfg.get("header_patterns", [])
        ]
        signature = cfg.get("signature_pattern")
        self.signature_re = (
            re.compile(str(signature), re.IGNORECASE) if signature else None
        )
        heading = cfg.get("heading_pattern")
        self.heading_re = re.compile(str(heading)) if heading else None
        self.heading_level = int(cfg.get("heading_level", 2))

    def cast_match(self, line: str) -> str | None:
        candidate = norm(line)
        if not candidate or not self.cast:
            return None
        for cast, cast_norm in zip(self.cast, self.cast_norm):
            if candidate == cast_norm:
                return cast
        # Algunos OCR anteponen una etiqueta al nombre del personaje.
        for prefix in ("MECANOGRAFA ", "MECANÓGRAFA "):
            if candidate.startswith(prefix):
                rest = candidate[len(prefix):]
                for cast, cast_norm in zip(self.cast, self.cast_norm):
                    if rest == cast_norm:
                        return cast
        best, score = None, 0.0
        for cast, cast_norm in zip(self.cast, self.cast_norm):
            ratio = SequenceMatcher(None, candidate, cast_norm).ratio()
            if ratio > score:
                best, score = cast, ratio
        return best if score >= 0.82 else None

    def split_speaker(self, line: str) -> tuple[str, str] | None:
        match = re.match(
            r"^([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ .]{2,44}?)\s+(.+)$",
            line,
        )
        if not match:
            return None
        name = self.cast_match(match.group(1))
        rest = match.group(2)
        if name and (rest[:1].islower() or rest[:1] in "(¿¡\"«"):
            return name, rest
        return None

    def clean_line(self, line: str) -> str | None:
        line = line.strip()
        if not line:
            return ""
        line = re.sub(r"^[|>'`]+\s*", "", line)
        line = re.sub(r"^[-–]\s+", "", line)
        line = re.sub(r"\s+[|]+$", "", line).strip()
        if not line:
            return None
        header_candidate = re.sub(r"^[^A-Za-zÁÉÍÓÚÜÑ]+", "", line).rstrip(".").strip()
        for header_re in self.header_res:
            if header_re.match(header_candidate) or header_re.match(line):
                return None
        if (
            self.page_re.match(line)
            or (self.signature_re and self.signature_re.match(line))
        ):
            return None
        if (
            re.fullmatch(r"[A-ZÁÉÍÓÚÑ]{1,3}(?: [A-ZÁÉÍÓÚÑ])?:?", line)
            and norm(line) not in self.cast_norm
        ):
            return None
        if SYMBOLS_RE.match(line):
            return None
        if (
            re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", line)
            and norm(line) not in self.cast_norm
        ):
            return None
        return line

    def tidy(self, text: str) -> str:
        text = re.sub(r'(?<=[a-záéíóúüñ])[“”"«»](?=[a-záéíóúüñ])', "", text)
        text = re.sub(r"\s+([,.;:!?])", r"\1", text)
        text = re.sub(r"([¿¡])\s+", r"\1", text)
        text = text.replace("i, 0, u", "i, o, u")
        return text

    def parse_page(self, text: str) -> tuple[list[Para], list[tuple[str, str]]]:
        lines: list[str] = []
        for raw in text.splitlines():
            cleaned = self.clean_line(raw)
            if cleaned is not None:
                lines.append(cleaned)

        # Notas al pie de página.
        notes: list[tuple[str, str]] = []
        main: list[str] = []
        index = 0
        total = len(lines)
        while index < total:
            line = lines[index]
            match = self.note_re.match(line) if line else None
            if match:
                parts = [self.note_re.sub("", line)]
                j = index + 1
                while j < total and lines[j] and not self.note_re.match(lines[j]):
                    parts.append(lines[j])
                    j += 1
                candidate = self.join_lines(parts)
                if (
                    j >= total - 1
                    or index > total * self.note_position
                    or any(hint in candidate for hint in self.note_hints)
                ):
                    notes.append((match.group(1), candidate))
                    index = j
                    continue
            main.append(line)
            index += 1

        if self.mode == "prose":
            paras = self.parse_prose(main)
        else:
            paras = self.parse_play(main, notes)
        return paras, notes

    def parse_prose(self, main: list[str]) -> list[Para]:
        paras: list[Para] = []
        buffer: list[str] = []

        def flush() -> None:
            if buffer:
                paras.append(Para("text", self.join_lines(buffer)))
                buffer.clear()

        for line in main:
            if not line:
                flush()
                continue
            if self.heading_re and self.heading_re.match(line):
                flush()
                paras.append(Para("heading", line))
                continue
            buffer.append(line)
        flush()
        return paras

    def parse_play(
        self, main: list[str], notes: list[tuple[str, str]]
    ) -> list[Para]:
        del notes
        paras: list[Para] = []
        text_buf: list[str] = []
        stage_buf: list[str] = []

        def flush_text() -> None:
            if text_buf:
                paras.append(Para("text", self.join_lines(text_buf)))
                text_buf.clear()

        def flush_stage() -> None:
            if stage_buf:
                paras.append(Para("stage", self.join_lines(stage_buf)))
                stage_buf.clear()

        def flush_all() -> None:
            flush_text()
            flush_stage()

        index = 0
        total = len(main)
        while index < total:
            line = main[index]
            if not line:
                if stage_buf:
                    nxt = next((x for x in main[index + 1:] if x), "")
                    if not (nxt and uppercase_ratio(nxt) > self.case_ratio):
                        flush_stage()
                elif text_buf and text_buf[-1].endswith("-"):
                    pass
                elif text_buf and not TERMINAL_RE.search(text_buf[-1]):
                    pass
                else:
                    flush_text()
                index += 1
                continue

            if self.act_re.match(line) and len(line) <= self.act_max_len:
                flush_all()
                paras.append(Para("act", line))
                index += 1
                continue

            if stage_buf and not TERMINAL_RE.search(self.join_lines(stage_buf)):
                stage_buf.append(line)
                index += 1
                continue

            split = self.split_speaker(line)
            if split:
                flush_all()
                paras.append(Para("speaker", split[0]))
                text_buf.append(split[1])
                index += 1
                continue

            name = (
                self.cast_match(line)
                if uppercase_ratio(line) > self.case_ratio
                and len(line) <= self.speaker_max_len
                else None
            )
            if name:
                flush_all()
                paras.append(Para("speaker", name))
                index += 1
                continue

            if stage_buf and uppercase_ratio(line) > self.case_ratio:
                stage_buf.append(line)
                index += 1
                continue

            if len(line) > self.stage_min_len and uppercase_ratio(line) > self.case_ratio:
                flush_text()
                stage_buf.append(line)
                index += 1
                continue

            flush_stage()
            text_buf.append(line)
            index += 1

        flush_all()
        return paras

    @staticmethod
    def join_lines(lines: list[str]) -> str:
        result = lines[0]
        for line in lines[1:]:
            if result.endswith("-"):
                result = result.rstrip("-") + line
            else:
                result += " " + line
        return re.sub(r"\s+", " ", result).strip()


def load_corrections(path: Path) -> list[tuple[str, str]]:
    if not path.exists():
        return []
    corrections: list[tuple[str, str]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            raise BookgenError(f"Corrección inválida en {path}:{number}")
        old = parts[0].replace("\\n", "\n")
        new = parts[1].replace("\\n", "\n")
        corrections.append((old, new))
    return corrections


def front_matter(package: Path, manifest: dict, cfg: dict) -> str:
    configured = cfg.get("front_matter")
    if configured:
        path = package / str(configured)
        if path.exists():
            return path.read_text(encoding="utf-8").rstrip() + "\n\n"
    parts = [f"# {manifest['title']}"]
    if manifest.get("subtitle"):
        parts.append(f"*{manifest['subtitle']}*")
    if manifest.get("author"):
        parts.append(f"**{manifest['author']}**")
    return "\n\n".join(parts).rstrip() + "\n\n"


def build_markdown(
    package: Path, config: dict, *, force: bool = False, progress=None
) -> Path:
    del force
    manifest = load_manifest(package, check_files=False)
    if progress:
        progress("Reconstruyendo Markdown...")
    cfg = config.get("structure", {})
    rules = StructureRules(cfg)
    ocr_dir = package / "ocr"

    skip_pages = {int(page) for page in cfg.get("skip_pages", [])}
    parsed_pages: list[tuple[list[Para], list[tuple[str, str]]]] = []
    for index in range(1, len(manifest["pages"]) + 1):
        if index in skip_pages:
            continue
        path = ocr_dir / f"{index:04d}.txt"
        if not path.exists():
            raise BookgenError(
                f"Falta el OCR de la página {index}: {path}. Ejecuta 'bookgen ocr'."
            )
        paras, notes = rules.parse_page(path.read_text(encoding="utf-8", errors="replace"))
        parsed_pages.append((paras, notes))

    seen_notes: dict[str, str] = {}
    all_notes: list[tuple[str, str]] = []
    notes_by_page: list[tuple[list[Para], list[tuple[str, str]]]] = []

    for paras, notes in parsed_pages:
        keys: list[tuple[str, str]] = []
        for number, note in notes:
            key = number
            if key in seen_notes:
                extra = 2
                while f"{number}-{extra}" in seen_notes:
                    extra += 1
                key = f"{number}-{extra}"
            seen_notes[key] = note
            keys.append((key, number))
        for key, number in keys:
            for para in paras:
                if para.kind == "text" and f"({number})" in para.text:
                    para.text = para.text.replace(f"({number})", f"[^{key}]", 1)
                    break
        for (key, _), (_, note) in zip(keys, notes):
            all_notes.append((key, note))
        notes_by_page.append((paras, notes))

    all_paras: list[Para] = []
    for paras, _ in notes_by_page:
        if paras and all_paras:
            previous, nxt = all_paras[-1], paras[0]
            if previous.kind == "text" and nxt.kind == "text":
                tail, head = previous.text, nxt.text
                if tail.endswith("-") and not tail.endswith("--"):
                    previous.text = tail[:-1] + head
                    paras = paras[1:]
                elif not TERMINAL_RE.search(tail):
                    previous.text = tail + " " + head
                    paras = paras[1:]
        all_paras.extend(paras)

    body: list[str] = []
    act_index = 0
    has_acts = any(para.kind == "act" for para in all_paras)
    started = not has_acts
    for para in all_paras:
        if para.kind == "act":
            started = True
            if act_index < len(rules.act_names):
                label = rules.act_names[act_index]
            else:
                label = str(act_index + 1)
            body.append(f"\n## {rules.act_label} {label}\n")
            act_index += 1
            continue
        if not started:
            continue
        if para.kind == "speaker":
            body.append(f"\n**{para.text}**\n")
        elif para.kind == "stage":
            body.append(f"\n*{para.text}*\n")
        elif para.kind == "heading":
            body.append("\n" + "#" * rules.heading_level + f" {para.text}\n")
        elif (
            para.text.startswith("(")
            and para.text.endswith(")")
            and para.text.count("(") == 1
            and len(para.text) < 300
        ):
            body.append(f"\n*{para.text}*\n")
        else:
            body.append(rules.tidy(para.text) + "\n")

    body_md = "\n".join(body).strip()
    used = set(re.findall(r"\[\^([^\]]+)\]", body_md))
    unused = [key for key, _ in all_notes if key not in used]
    if len(unused) == 1:
        match = re.search(r"\((\d{1,2})\)", body_md)
        if match:
            body_md = (
                body_md[:match.start()]
                + f"[^{unused[0]}]"
                + body_md[match.end():]
            )

    header = front_matter(package, manifest, cfg)
    md = header + body_md + "\n"
    if all_notes:
        md += "\n" + "\n".join(f"[^{key}]: {note}" for key, note in all_notes) + "\n"

    corrections_path = package / str(cfg.get("corrections_file", "corrections.tsv"))
    for old, new in load_corrections(corrections_path):
        md = md.replace(old, new)

    out_path = package / "build" / f"{manifest['id']}.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    summary = (
        f"Markdown: {out_path} ({len(md)} caracteres, "
        f"{act_index} actos, {len(all_notes)} notas)"
    )
    print(summary)
    if progress:
        progress(summary)
    return out_path
