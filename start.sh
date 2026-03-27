#!/usr/bin/env bash
# Start the Textual control UI in the browser (textual-serve). Default port: PORT+1 (see config.py).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
exec "$ROOT/web.sh" "$@"
