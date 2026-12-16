#!/usr/bin/env bash
# Lanza la interfaz gráfica usando el Tesseract local extraído en /tmp/opencode/debs/root.
# Se puede cambiar la raíz con BOOKGEN_TESSERACT_ROOT.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TESS_ROOT="${BOOKGEN_TESSERACT_ROOT:-/tmp/opencode/debs/root}"

if [[ -x "$TESS_ROOT/usr/bin/tesseract" ]]; then
  export BOOKGEN_TESSERACT="$TESS_ROOT/usr/bin/tesseract"
  export BOOKGEN_TESSDATA="$TESS_ROOT/usr/share/tesseract-ocr/5/tessdata"
  export BOOKGEN_TESSERACT_LIB="$TESS_ROOT/usr/lib/x86_64-linux-gnu"
else
  echo "Aviso: no se encontró Tesseract local en $TESS_ROOT; se usará el del sistema." >&2
fi

exec "$SCRIPT_DIR/launch-gui.sh" "$@"
