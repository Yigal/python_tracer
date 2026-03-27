"""Entry: `python -m tui` (terminal), `python -m tui web` (browser), `python -m tui child` (spawned by textual-serve)."""
from __future__ import annotations

import sys


def _cli() -> None:
    argv = sys.argv[1:]
    if argv and argv[0] == "child":
        # Spawned by textual-serve with TEXTUAL_DRIVER=WebDriver — same TracerControlApp as terminal.
        from tui.app import main

        main()
        return
    if argv and argv[0] == "web":
        from tui.web import serve_web

        serve_web()
        return
    from tui.app import main

    main()


if __name__ == "__main__":
    _cli()
