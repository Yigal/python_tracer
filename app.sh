#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

if ! python3 -c "import textual" 2>/dev/null; then
  echo "Installing dependencies…"
  python3 -m pip install -q -r "$ROOT/requirements.txt"
fi

exec python3 -m tui "$@"
