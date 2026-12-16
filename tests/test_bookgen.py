from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image  # noqa: E402

from bookgen.adapters import import_images, import_pdf  # noqa: E402
from bookgen.adapters.base import ImportOptions  # noqa: E402
from bookgen.manifest import load_manifest, new_manifest, save_manifest  # noqa: E402
from bookgen.pipeline import run_ocr  # noqa: E402
from bookgen.pipeline.structure import build_markdown  # noqa: E402
from bookgen.service import GenerateOptions, generate_book  # noqa: E402


class ImagesAdapterTest(unittest.TestCase):
    def test_import_sorts_naturally_and_sets_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src"
            src.mkdir()
            for name, color in [("10.png", "red"), ("2.png", "blue")]:
                Image.new("RGB", (40, 60), color).save(src / name)
            out = tmp_path / "pkg"
            options = ImportOptions(title="Libro de prueba", author="Autor", language="es")
            path = import_images(src, out, options)
            data = load_manifest(out)
            self.assertEqual(path, out / "manifest.json")
            self.assertEqual(data["title"], "Libro de prueba")
            self.assertEqual(data["author"], "Autor")
            self.assertEqual(len(data["pages"]), 2)
            self.assertEqual(data["pages"][0]["label"], "2")
            self.assertEqual(data["pages"][1]["label"], "10")
            self.assertTrue((out / data["pages"][0]["file"]).exists())

    def test_split_vertical_creates_two_pages_per_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src"
            src.mkdir()
            Image.new("RGB", (200, 300), "white").save(src / "hoja.png")
            out = tmp_path / "pkg"
            options = ImportOptions(
                title="Hojas", split_vertical=True, book_id="hojas"
            )
            import_images(src, out, options)
            data = load_manifest(out)
            self.assertEqual(len(data["pages"]), 2)
            self.assertEqual(data["pages"][0]["width"], 100)
            self.assertEqual(data["pages"][0]["label"], "hojaa")
            self.assertEqual(data["pages"][1]["label"], "hojab")


@unittest.skipUnless(shutil.which("pdftoppm"), "pdftoppm no está instalado")
class PdfAdapterTest(unittest.TestCase):
    def test_import_pdf_rasterizes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf = tmp_path / "libro.pdf"
            Image.new("RGB", (300, 400), "white").save(pdf, "PDF")
            out = tmp_path / "pkg"
            options = ImportOptions(title="PDF de prueba", dpi=72, book_id="pdf-prueba")
            import_pdf(pdf, out, options)
            data = load_manifest(out)
            self.assertGreaterEqual(len(data["pages"]), 1)
            self.assertEqual(data["source"]["type"], "pdf")
            self.assertTrue((out / data["pages"][0]["file"]).exists())


class StructureTest(unittest.TestCase):
    def _make_package(self, tmp_path: Path) -> Path:
        package = tmp_path / "pkg"
        package.mkdir()
        data = new_manifest(
            book_id="prueba",
            title="Prueba",
            author="Autora",
            language="es",
            source={"type": "images", "uri": "x"},
        )
        data["pages"] = [
            {"file": "pages/0001.png", "label": "1"},
            {"file": "pages/0002.png", "label": "2"},
        ]
        save_manifest(package, data)
        (package / "ocr").mkdir()
        (package / "ocr" / "0001.txt").write_text(
            "MAYAKOVSKY\n\nACTO PRIMERO\n\nANA\n\nHola, Luis.\n\n"
            "LUIS\n\n(Se va.) Adiós. (1)\n\n(1) Nota de prueba.\n",
            encoding="utf-8",
        )
        (package / "ocr" / "0002.txt").write_text(
            "ANA\n\nOtra frase.\n", encoding="utf-8"
        )
        (package / "front.md").write_text(
            "# Prueba\n\n**Autora**\n\n## Personajes\n\n- **Ana**\n",
            encoding="utf-8",
        )
        (package / "corrections.tsv").write_text(
            "Hola, Luis.\tHola, Luis corregido.\n", encoding="utf-8"
        )
        return package

    def test_play_with_cast_notes_and_corrections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            package = self._make_package(Path(tmp))
            config = {
                "structure": {
                    "mode": "play",
                    "cast": ["ANA", "LUIS"],
                    "act_pattern": r"^ACTO\b.{0,10}$",
                    "act_names": ["primero"],
                    "header_patterns": [r"^MAYAKOVSKY$"],
                    "front_matter": "front.md",
                    "corrections_file": "corrections.tsv",
                }
            }
            md_path = build_markdown(package, config)
            text = md_path.read_text(encoding="utf-8")
            self.assertIn("## Acto primero", text)
            self.assertIn("**ANA**", text)
            self.assertIn("**LUIS**", text)
            self.assertIn("Hola, Luis corregido.", text)
            self.assertIn("[^1]", text)
            self.assertIn("[^1]: Nota de prueba.", text)
            self.assertNotIn("MAYAKOVSKY", text)
            self.assertNotIn("(1)", text)

    def test_prose_mode_joins_paragraphs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "pkg"
            package.mkdir()
            data = new_manifest(book_id="prosa", title="Prosa")
            data["pages"] = [{"file": "pages/0001.png", "label": "1"}]
            save_manifest(package, data)
            (package / "ocr").mkdir()
            (package / "ocr" / "0001.txt").write_text(
                "Primera línea\ncontinúa aquí.\n\nOtro párrafo.\n",
                encoding="utf-8",
            )
            config = {"structure": {"mode": "prose", "corrections_file": "none.tsv"}}
            text = build_markdown(package, config).read_text(encoding="utf-8")
            self.assertIn("# Prosa", text)
            self.assertIn("Primera línea continúa aquí.", text)
            self.assertIn("Otro párrafo.", text)


@unittest.skipUnless(shutil.which("pandoc"), "pandoc no está instalado")
class ServiceTest(unittest.TestCase):
    def test_generate_book_from_images_with_mocked_ocr(self) -> None:
        def fake_ocr(package: Path, config: dict, *, force: bool = False, progress=None) -> list[Path]:
            del config, force
            if progress:
                progress("OCR simulado")
            ocr_dir = package / "ocr"
            ocr_dir.mkdir(parents=True, exist_ok=True)
            target = ocr_dir / "0001.txt"
            target.write_text("ANA\n\nHola mundo.\n", encoding="utf-8")
            return [target]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src"
            src.mkdir()
            Image.new("RGB", (120, 160), "white").save(src / "pagina.png")
            out = tmp_path / "out"
            options = GenerateOptions(
                source_type="images",
                source_path=src,
                output_dir=out,
                title="Libro de prueba",
                author="Autora",
                subtitle="Subtítulo",
                mode="play",
                cast=["ANA"],
                cover=False,
                overwrite=True,
            )
            with mock.patch("bookgen.service.run_ocr", side_effect=fake_ocr), mock.patch(
                "bookgen.service.cache_root", return_value=tmp_path / "cache"
            ):
                result = generate_book(options)
            self.assertTrue(result.epub_path.exists())
            self.assertEqual(result.epub_path.name, "libro-de-prueba.epub")
            self.assertTrue(result.markdown_path.exists())
            self.assertEqual(result.warnings, [])
            md = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("# Libro de prueba", md)
            self.assertIn("**ANA**", md)
            self.assertIn("Hola mundo.", md)

    def test_first_page_cover_uses_first_image_and_skips_it_in_text(self) -> None:
        def fake_ocr(package: Path, config: dict, *, force: bool = False, progress=None) -> list[Path]:
            del config, force, progress
            ocr_dir = package / "ocr"
            ocr_dir.mkdir(parents=True, exist_ok=True)
            (ocr_dir / "0001.txt").write_text("TEXTO DE LA PORTADA\n", encoding="utf-8")
            (ocr_dir / "0002.txt").write_text("ANA\n\nHola mundo.\n", encoding="utf-8")
            return [ocr_dir / "0002.txt"]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src"
            src.mkdir()
            Image.new("RGB", (120, 160), "red").save(src / "01_portada.png")
            Image.new("RGB", (120, 160), "white").save(src / "02_pagina.png")
            out = tmp_path / "out"
            options = GenerateOptions(
                source_type="images",
                source_path=src,
                output_dir=out,
                title="Con portada escaneada",
                mode="play",
                cast=["ANA"],
                cover=True,
                cover_source="first_page",
                overwrite=True,
            )
            with mock.patch("bookgen.service.run_ocr", side_effect=fake_ocr), mock.patch(
                "bookgen.service.cache_root", return_value=tmp_path / "cache"
            ):
                result = generate_book(options)
            md = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("Hola mundo.", md)
            self.assertNotIn("TEXTO DE LA PORTADA", md)
            config_text = (result.package_dir / "book.toml").read_text(encoding="utf-8")
            self.assertIn('image = "pages/0001.png"', config_text)
            self.assertIn("skip_pages = [1]", config_text)
            self.assertEqual(result.warnings, [])


class OcrTest(unittest.TestCase):
    def test_run_ocr_skips_pages_marked_on_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "src"
            src.mkdir()
            Image.new("RGB", (40, 60), "white").save(src / "01.png")
            Image.new("RGB", (40, 60), "white").save(src / "02.png")
            package = tmp_path / "pkg"
            import_images(
                src,
                package,
                ImportOptions(title="OCR", book_id="ocr-prueba"),
            )
            config = {"ocr": {}, "structure": {"skip_pages": [1]}}
            with mock.patch(
                "bookgen.pipeline.ocr.reconstruct_page", return_value="texto"
            ) as mocked:
                outputs = run_ocr(package, config)
            self.assertEqual([p.name for p in outputs], ["0002.txt"])
            self.assertFalse((package / "ocr" / "0001.txt").exists())
            self.assertTrue((package / "ocr" / "0002.txt").exists())
            self.assertEqual(mocked.call_count, 1)


class ManifestTest(unittest.TestCase):
    def test_manifest_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            data = new_manifest(book_id="x", title="X")
            data["pages"] = [{"file": "pages/0001.png"}]
            save_manifest(package, data)
            loaded = load_manifest(package, check_files=False)
            self.assertEqual(loaded["id"], "x")
            self.assertEqual(loaded["pages"][0]["file"], "pages/0001.png")


if __name__ == "__main__":
    unittest.main()
