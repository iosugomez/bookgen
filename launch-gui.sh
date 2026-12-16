#!/usr/bin/env bash
# Launch the bookgen graphical interface using the project's virtual environment.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/bookgen-gui" ]]; then
  exec ".venv/bin/bookgen-gui" "$@"
fi

if command -v bookgen-gui >/dev/null 2>&1; then
  exec bookgen-gui "$@"
fi

echo "bookgen-gui was not found." >&2
echo "Set up the environment with:" >&2
echo "  python3 -m venv .venv && .venv/bin/pip install -e ." >&2
exit 1
