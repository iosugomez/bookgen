#!/usr/bin/env bash
# Lanza la interfaz gráfica de bookgen usando el entorno virtual del proyecto.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/bookgen-gui" ]]; then
  exec ".venv/bin/bookgen-gui" "$@"
fi

if command -v bookgen-gui >/dev/null 2>&1; then
  exec bookgen-gui "$@"
fi

echo "No se encontró bookgen-gui." >&2
echo "Prepara el entorno con:" >&2
echo "  python3 -m venv .venv && .venv/bin/pip install -e ." >&2
exit 1
