# bookgen

Convierte libros escaneados (imágenes o PDF) en Markdown y EPUB de texto.

El flujo es local y sin red:

```text
imágenes / PDF -> paquete normalizado -> OCR -> estructura -> Markdown -> EPUB
```

## Requisitos

- Python 3.11 o superior
- [Pillow](https://python-pillow.org/)
- [Pandoc](https://pandoc.org/)
- Tesseract con el paquete de idioma correspondiente (por ejemplo `spa`)
- Poppler (`pdftoppm`) para importar PDF

## Instalación

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Uso rápido

### Desde un PDF

```bash
bookgen import pdf libro.pdf \
  --out libros/mi-libro \
  --title "Mi libro" \
  --author "Autora" \
  --language es \
  --dpi 300

bookgen build libros/mi-libro
```

`import` crea un `book.toml` básico si no existe. Para un libro de teatro hay
que editar `book.toml` y añadir la lista de personajes (`cast`).

### Desde imágenes

```bash
bookgen import images ./paginas \
  --out libros/mi-libro \
  --title "Mi libro" \
  --author "Autora" \
  --language es
```

Si cada imagen contiene dos páginas enfrentadas:

```bash
bookgen import images ./hojas \
  --out libros/mi-libro \
  --title "Mi libro" \
  --split-vertical
```

Opciones útiles de `import`:

- `--link`: enlaza los PNG en vez de copiarlos (útil para pruebas locales).
- `--force`: vuelve a crear el manifiesto y las páginas.
- `--id`: fuerza el identificador del libro.
- En `pdf`: `--dpi`, `--first-page`, `--last-page`.

### Construir

```bash
bookgen build libros/mi-libro
```

Genera:

```text
libros/mi-libro/build/mi-libro.md
libros/mi-libro/build/mi-libro.epub
```

Y ejecuta una revisión de notas, XML y enlaces internos.

Comandos por fases:

```bash
bookgen ocr libros/mi-libro
bookgen markdown libros/mi-libro
bookgen epub libros/mi-libro
bookgen check libros/mi-libro
bookgen info libros/mi-libro
```

## Paquete de un libro

```text
libros/mi-libro/
  manifest.json       # datos del libro, origen y páginas
  book.toml           # configuración de OCR, estructura, render y portada
  corrections.tsv     # correcciones manuales de OCR
  front.md            # texto inicial opcional (título, personajes, etc.)
  pages/0001.png      # páginas normalizadas
  pages/0002.png
  ocr/0001.txt        # caché de OCR, regenerable
  build/              # Markdown y EPUB generados
```

### `manifest.json`

Guarda los datos que no dependen de cómo se procesa el libro: título, autor,
idioma, origen, lista ordenada de páginas y dimensiones. Normalmente lo crea
`bookgen import`; no hace falta editarlo a mano.

### `book.toml`

Ejemplo para un libro de teatro:

```toml
[ocr]
tesseract = "tesseract"
language = "spa"
psm = 4

[structure]
mode = "play"
cast = ["ANA", "LUIS"]
act_names = ["primero", "segundo"]
act_pattern = '^ACTO\b.{0,10}$'
header_patterns = ['^MI LIBRO$']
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
footer = "Traducción del ruso"
```

Para un libro de prosa:

```toml
[structure]
mode = "prose"
heading_pattern = '^CAPÍTULO\b'
corrections_file = "corrections.tsv"
```

En modo `prose` no se detectan personajes ni acotaciones: se unen líneas en
párrafos separados por líneas en blanco.

### Correcciones de OCR

`corrections.tsv` contiene una corrección por línea:

```text
texto_original<TAB>texto_corregido
```

Las líneas que empiezan por `#` son comentarios. Se admiten `\n` literales en
el texto para representar saltos de línea.

### Tesseract y rutas personalizadas

Si Tesseract no está en el `PATH`, se puede indicar su ruta en `[ocr]`:

```toml
[ocr]
tesseract = "/ruta/a/tesseract"
tessdata = "/ruta/a/tessdata"
ld_library_path = "/ruta/a/librerias"
```

## Portada

Por defecto se genera una portada constructivista con Pillow. Se puede
configurar en `[cover]`:

- `template`: `constructivist`, `plain` o `none`.
- `subtitle_lines`: líneas fijas del subtítulo.
- `footer`: texto inferior.
- `background`, `accent`, `ink`: colores `#rrggbb`.
- `serif_font`, `sans_bold_font`, `sans_font`: rutas a fuentes TTF.
- `image`: ruta a una portada propia dentro del paquete (tiene prioridad).

### Portada incluida en el PDF o en las imágenes

Si el PDF ya trae su propia portada en la primera página, en la interfaz elige
**«Primera página del archivo (no va al texto)»**. En ese caso:

- La primera página se usa como imagen de portada del EPUB.
- Esa primera página se omite del OCR y del texto del libro.
- Se configura como `image = "pages/0001.png"` en `[cover]` y `skip_pages = [1]`
  en `[structure]`.

Si quieres hacerlo a mano en `book.toml`:

```toml
[structure]
skip_pages = [1]

[cover]
enabled = true
image = "pages/0001.png"
```

## Interfaz gráfica (Linux)

```bash
bookgen-gui
# o también
bookgen gui
```

Desde la raíz del proyecto hay dos lanzadores:

```bash
./launch-gui.sh                    # usa el entorno virtual del proyecto
./launch-gui-local-tesseract.sh    # además configura el Tesseract local
```

Requiere Tk (`python3-tk` en Debian/Ubuntu). La ventana permite:

- Elegir entre **archivo PDF** o **directorio de imágenes** (con opción de dividir
  hojas verticalmente).
- Rellenar título, autor, subtítulo, idioma, modo (Teatro/Prosa), idioma de OCR y
  personajes para teatro.
- Elegir la carpeta de salida (por defecto, la raíz del proyecto).
- Elegir el tipo de portada (generada, primera página del archivo o sin portada)
  y sobrescribir resultados existentes.
- Pulsar **Generar EPUB** y ver el progreso en el registro.

Los archivos generados (`<id>.epub` y `<id>.md`) se copian a la carpeta de salida
elegida. Las páginas normalizadas y la caché de OCR se guardan en
`~/.cache/bookgen/` (configurable con `BOOKGEN_CACHE_DIR`).

Si Tesseract no está en el `PATH`, la interfaz admite las variables de entorno:

```bash
BOOKGEN_TESSERACT=/ruta/a/tesseract \
BOOKGEN_TESSDATA=/ruta/a/tessdata \
BOOKGEN_TESSERACT_LIB=/ruta/a/librerias \
bookgen-gui
```

## Ejemplo incluido: *El baño*

En `libros/el-bano/` está la configuración del libro de Maiakovski como caso
de prueba del motor. Las imágenes de las páginas y el OCR no se incluyen en el
repositorio; en local se pueden regenerar a partir del escaneo o reimportar con
`bookgen import images`.

Para construir el ejemplo localmente:

```bash
bookgen build libros/el-bano --skip-ocr
```

## Pruebas

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Las pruebas cubren los adaptadores de imágenes y PDF, el manifiesto, la
reconstrucción de texto de teatro con notas y correcciones, y el modo prosa.

## Limitaciones

- La detección de personajes, acotaciones y notas es heurística y depende de
  la configuración del libro.
- Un OCR de un escaneo antiguo puede tener errores; las correcciones manuales
  se guardan aparte para no ensuciar el código.
- Solo se incluyen adaptadores locales de imágenes y PDF. No hay descarga
  desde URLs ni scrapers.
- No se incluye OCR para textos ya digitales (EPUB/HTML); el foco es material
  escaneado.
