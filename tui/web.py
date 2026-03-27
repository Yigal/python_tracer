"""Browser wrapper: textual-serve runs the same `tui.app.main()` as the terminal via `python -m tui child`."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def serve_web() -> None:
    os.environ.setdefault("PYTHONPATH", str(ROOT))
    from config import WEB_PORT_DEFAULT

    port = int(os.environ.get("WEB_PORT", str(WEB_PORT_DEFAULT)))
    host = os.environ.get("WEB_HOST", "0.0.0.0")

    try:
        from textual_serve.server import Server
    except ImportError as exc:
        sys.stderr.write(
            "textual-serve is required for the web UI. Install with:\n"
            "  pip install textual-serve\n"
        )
        raise SystemExit(1) from exc

    # Same TracerControlApp code as terminal: child runs `python -m tui child` → tui.app.main()
    cmd = f'cd "{ROOT}" && PYTHONPATH="{ROOT}" "{sys.executable}" -m tui child'
    server = Server(
        cmd,
        host=host,
        port=port,
        title="python_tracer",
    )
    server.serve()


def main() -> None:
    """Alias for `python -m tui.web`."""
    serve_web()


if __name__ == "__main__":
    main()
