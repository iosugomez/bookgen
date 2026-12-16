# bookgen

> **Fully generated with AI.** This tool — code, tests, and documentation — was
> generated entirely with AI.

Converts scanned books (images or PDF) into Markdown and text EPUB files.

The pipeline runs locally and needs no network:

```text
images / PDF -> normalized package -> OCR -> structure -> Markdown -> EPUB
```

## Requirements

- Python 3.11 or newer
- [Pillow](https://python-pillow.org/)
- [Pandoc](https://pandoc.org/)
- Tesseract with the corresponding language data (for example `eng` or `spa`)
- Poppler (`pdftoppm`) to import PDF files

## Installation

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Quick start

### From a PDF

```bash
bookgen import pdf book.pdf \
  --out books/my-book \
  --title "My book" \
  --author "Author" \
  --language en \
  --dpi 300

bookgen build books/my-book
```

`import` creates a basic `book.toml` if it does not exist. For a play, edit
`book.toml` and add the cast list (`cast`).

### From images

```bash
bookgen import images ./pages \
  --out books/my-book \
  --title "My book" \
  --author "Author" \
  --language en
```

If each image contains two facing pages:

```bash
bookgen import images ./sheets \
  --out books/my-book \
  --title "My book" \
  --split-vertical
```

Useful `import` options:

- `--link`: symlink the PNG files instead of copying them (useful for local tests).
- `--force`: recreate the manifest and pages.
- `--id`: force the book identifier.
- For `pdf`: `--dpi`, `--first-page`, `--last-page`.

### Build

```bash
bookgen build books/my-book
```

Produces:

```text
books/my-book/build/my-book.md
books/my-book/build/my-book.epub
```

It also checks footnotes, XML, and internal links.

Individual pipeline commands:

```bash
bookgen ocr books/my-book
bookgen markdown books/my-book
bookgen epub books/my-book
bookgen check books/my-book
bookgen info books/my-book
```

## Book package

```text
books/my-book/
  manifest.json       # book data, source, and pages
  book.toml           # OCR, structure, render, and cover configuration
  corrections.tsv     # manual OCR corrections
  front.md            # optional opening text (title, characters, etc.)
  pages/0001.png      # normalized pages
  pages/0002.png
  ocr/0001.txt        # regenerable OCR cache
  build/              # generated Markdown and EPUB
```

### `manifest.json`

Stores the data that does not depend on how the book is processed: title,
author, language, source, ordered page list, and dimensions. It is normally
created by `bookgen import`; you do not need to edit it by hand.

### `book.toml`

Example for a play:

```toml
[ocr]
tesseract = "tesseract"
language = "eng"
psm = 4

[structure]
mode = "play"
cast = ["ANA", "LOUIS"]
act_names = ["one", "two"]
act_pattern = '^ACT\b.{0,10}$'
header_patterns = ['^MY BOOK$']
signature_pattern = ''
note_pattern = '^\((\d{1,3})\)\s*'
front_matter = "front.md"
corrections_file = "corrections.tsv"

[render]
toc = true
toc_depth = 2
split_level = 2
title_page = false
css = "style.css"

[cover]
enabled = true
template = "constructivist"
footer = "Translated from Russian"
```

For prose:

```toml
[structure]
mode = "prose"
heading_pattern = '^CHAPTER\b'
corrections_file = "corrections.tsv"
```

In `prose` mode there is no character or stage-direction detection: lines are
joined into paragraphs separated by blank lines.

### OCR corrections

`corrections.tsv` contains one correction per line:

```text
original_text<TAB>corrected_text
```

Lines starting with `#` are comments. Literal `\n` sequences in either field
represent line breaks.

### Tesseract and custom paths

If Tesseract is not on `PATH`, set its path in `[ocr]`:

```toml
[ocr]
tesseract = "/path/to/tesseract"
tessdata = "/path/to/tessdata"
ld_library_path = "/path/to/libraries"
```

## Cover

By default, a constructivist cover is generated with Pillow. It can be
configured in `[cover]`:

- `template`: `constructivist`, `plain`, or `none`.
- `subtitle_lines`: fixed subtitle lines.
- `footer`: bottom text.
- `background`, `accent`, `ink`: `#rrggbb` colors.
- `serif_font`, `sans_bold_font`, `sans_font`: paths to TTF fonts.
- `image`: path to a custom cover inside the package (takes priority).

### Cover included in the PDF or images

If the PDF already has its own cover on the first page, choose
**"First page of the file (not included in text)"** in the graphical interface.
In that case:

- The first page is used as the EPUB cover image.
- That first page is skipped by OCR and omitted from the book text.
- It is configured as `image = "pages/0001.png"` in `[cover]` and
  `skip_pages = [1]` in `[structure]`.

To do it manually in `book.toml`:

```toml
[structure]
skip_pages = [1]

[cover]
enabled = true
image = "pages/0001.png"
```

## Graphical interface (Linux)

```bash
bookgen-gui
# or
bookgen gui
```

There are two launchers in the project root:

```bash
./launch-gui.sh                    # uses the project virtual environment
./launch-gui-local-tesseract.sh    # also configures local Tesseract
```

Requires Tk (`python3-tk` on Debian/Ubuntu). The window lets you:

- Choose a **PDF file** or an **image directory** (with an option to split
  sheets vertically).
- Fill in title, author, subtitle, language, mode (Play/Prose), OCR language,
  and cast for plays.
- Choose the output directory (defaults to the project root).
- Choose the cover type (generated, first page of the file, or no cover) and
  overwrite existing results.
- Click **Generate EPUB** and watch progress in the log.

Generated files (`<id>.epub` and `<id>.md`) are copied to the chosen output
directory. Normalized pages and the OCR cache are stored in `~/.cache/bookgen/`
(configurable with `BOOKGEN_CACHE_DIR`).

If Tesseract is not on `PATH`, the graphical interface supports these
environment variables:

```bash
BOOKGEN_TESSERACT=/path/to/tesseract \
BOOKGEN_TESSDATA=/path/to/tessdata \
BOOKGEN_TESSERACT_LIB=/path/to/libraries \
bookgen-gui
```

## Included example: *El baño*

`libros/el-bano/` contains the configuration for Maiakovski's book as an engine
regression case. Page images and OCR output are not committed to the repository;
they can be regenerated locally from the scan or reimported with
`bookgen import images`.

To build the example locally:

```bash
bookgen build libros/el-bano --skip-ocr
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The tests cover the image and PDF adapters, the manifest, play reconstruction
with notes and corrections, prose mode, OCR page skipping, cover handling, and
the end-to-end service.

## Limitations

- Character, stage-direction, and footnote detection is heuristic and depends on
  the book configuration.
- OCR of old scans can contain errors; manual corrections are stored separately
  so they do not clutter the code.
- Only local image and PDF adapters are included. There is no URL downloading or
  scraping.
- OCR for already digital texts (EPUB/HTML) is not included; the focus is scanned
  material.

---

*Fully generated with AI.*
