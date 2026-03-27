"""Shared configuration for API and TUI (not used by tracer/ — Hunter runs standalone)."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "6010"))
# Textual web (textual-serve) defaults to backend + 1 when WEB_PORT is unset
WEB_PORT_DEFAULT = PORT + 1
TRACER_DIR = PROJECT_ROOT / "tracer"
HUNTER_CSV = TRACER_DIR / "hunter_csv.py"
WORKSPACE_ROOT = Path(os.environ.get("WORKSPACE_ROOT", PROJECT_ROOT / "data" / "workspaces"))
