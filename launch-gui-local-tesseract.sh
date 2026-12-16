#!/usr/bin/env bash
# Launch the graphical interface using the local Tesseract extracted in /tmp/opencode/debs/root.
# Override the root with BOOKGEN_TESSERACT_ROOT.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TESS_ROOT="${BOOKGEN_TESSERACT_ROOT:-/tmp/opencode/debs/root}"

if [[ -x "$TESS_ROOT/usr/bin/tesseract" ]]; then
  export BOOKGEN_TESSERACT="$TESS_ROOT/usr/bin/tesseract"
  export BOOKGEN_TESSDATA="$TESS_ROOT/usr/share/tesseract-ocr/5/tessdata"
  export BOOKGEN_TESSERACT_LIB="$TESS_ROOT/usr/lib/x86_64-linux-gnu"
else
  echo "Warning: local Tesseract not found at $TESS_ROOT; using the system Tesseract." >&2
fi

exec "$SCRIPT_DIR/launch-gui.sh" "$@"
