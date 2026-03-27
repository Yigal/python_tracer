from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Checkbox, Footer, Header, Input, Label, RichLog, Static

from config import PORT, PROJECT_ROOT, WEB_PORT_DEFAULT

ROOT = PROJECT_ROOT


class TracerControlApp(App):
    """Textual front-end for the python_tracer FastAPI server."""

    TITLE = "python_tracer"
    CSS = """
    Screen { align: center top; }
    #main { width: 88; max-width: 100%; margin: 1 2; }
    #log { height: 14; border: tall $primary; background: $surface; min-height: 8; }
    .row { height: auto; margin-bottom: 1; }
    Label { margin-top: 1; color: $text-muted; }
    #status-line { margin-bottom: 1; color: $success; }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit", show=True),
        Binding("s", "focus_setup", "Setup", show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._port = PORT
        self._base = f"http://127.0.0.1:{self._port}"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="main"):
            yield Static(
                f"API base: [b]{self._base}[/b]  (PORT={self._port}) · "
                f"Web UI default: [b]http://127.0.0.1:{WEB_PORT_DEFAULT}[/b] (backend+1)",
                id="status-line",
            )
            with Horizontal(classes="row"):
                yield Button("Start server", id="btn-start", variant="success")
                yield Button("Stop server", id="btn-stop", variant="error")
                yield Button("Health", id="btn-health")
            yield Label("Git URL")
            yield Input(placeholder="https://github.com/Textualize/textual", id="git-url")
            yield Checkbox("Debug (full clone + hunter debug.env)", value=True, id="chk-debug")
            yield Label("Command (optional)")
            yield Input(placeholder="python -m pytest", id="cmd-opt")
            with Horizontal(classes="row"):
                yield Button("POST /setup", id="btn-setup", variant="primary")
            yield Label("Log")
            yield RichLog(id="log", highlight=True, markup=True)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#git-url", Input).focus()
        self._log("Starting API server in background…")
        self.bootstrap_server()

    def _log(self, msg: str) -> None:
        self.query_one("#log", RichLog).write(msg)

    @work(exclusive=True)
    async def bootstrap_server(self) -> None:
        await asyncio.to_thread(self._run_start_script)
        ok = await self._wait_for_health(max_wait_s=45.0)
        if ok:
            self._log("[green]Server is up — use Health or POST /setup.[/green]")
        else:
            self._log(
                "[yellow]Server did not respond to /health. "
                "Try [b]Start server[/b] or check server.log[/yellow]"
            )

    def _run_start_script(self) -> None:
        script = ROOT / "server.sh"
        if not script.is_file():
            self.call_from_thread(self._log, f"[red]Missing {script} — run from project root.[/red]")
            return
        r = subprocess.run(
            [str(script), "start"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=180,
            env={**os.environ, "PYTHONPATH": str(ROOT), "PORT": str(self._port)},
        )
        out = (r.stdout or "") + (r.stderr or "")
        if out.strip():
            self.call_from_thread(self._log, out.strip())

    async def _wait_for_health(self, *, max_wait_s: float) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_wait_s
        async with httpx.AsyncClient() as client:
            while loop.time() < deadline:
                try:
                    r = await client.get(f"{self._base}/health", timeout=2.0)
                    if r.status_code == 200:
                        return True
                except (httpx.HTTPError, OSError):
                    pass
                await asyncio.sleep(0.4)
        return False

    @on(Button.Pressed, "#btn-start")
    def on_start(self) -> None:
        self._log("— Start server —")
        self.worker_start()

    @work(exclusive=True)
    async def worker_start(self) -> None:
        await asyncio.to_thread(self._run_start_script)
        ok = await self._wait_for_health(max_wait_s=30.0)
        self._log("[green]Health OK[/green]" if ok else "[red]Health failed[/red]")

    @on(Button.Pressed, "#btn-stop")
    def on_stop(self) -> None:
        self._log("— Stop server —")
        self.worker_stop()

    @work(exclusive=True)
    async def worker_stop(self) -> None:
        script = ROOT / "server.sh"
        if not script.is_file():
            self._log("[red]server.sh not found[/red]")
            return

        def run_stop() -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [str(script), "stop"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=30,
            )

        r = await asyncio.to_thread(run_stop)
        out = (r.stdout or "") + (r.stderr or "")
        self._log(out.strip() or f"exit {r.returncode}")

    @on(Button.Pressed, "#btn-health")
    def on_health(self) -> None:
        self._log("— GET /health —")
        self.worker_health()

    @work(exclusive=True)
    async def worker_health(self) -> None:
        try:
            async with httpx.AsyncClient() as client:
                r = await client.get(f"{self._base}/health", timeout=10.0)
            self._log(f"[cyan]{r.status_code}[/cyan] {r.text}")
        except Exception as exc:
            self._log(f"[red]{exc}[/red]")

    @on(Button.Pressed, "#btn-setup")
    def on_setup(self) -> None:
        url = self.query_one("#git-url", Input).value.strip()
        if not url:
            self._log("[red]Enter a Git URL[/red]")
            return
        debug = self.query_one("#chk-debug", Checkbox).value
        cmd = self.query_one("#cmd-opt", Input).value.strip() or None
        self._log(f"— POST /setup —\n[dim]{url}[/dim]")
        self.worker_setup(url, debug, cmd)

    @work(exclusive=True)
    async def worker_setup(self, git_url: str, debug: bool, command: str | None) -> None:
        payload: dict = {"git_url": git_url, "debug": debug}
        if command:
            payload["command"] = command
        try:
            async with httpx.AsyncClient() as client:
                r = await client.post(
                    f"{self._base}/setup",
                    json=payload,
                    timeout=600.0,
                )
            try:
                body = r.json()
                pretty = json.dumps(body, indent=2)
            except json.JSONDecodeError:
                pretty = r.text
            if r.status_code >= 400:
                self._log(f"[red]{r.status_code}[/red]\n{pretty}")
            else:
                self._log(f"[green]{r.status_code}[/green]\n{pretty}")
        except Exception as exc:
            self._log(f"[red]{exc}[/red]")

    def action_focus_setup(self) -> None:
        self.query_one("#git-url", Input).focus()


def main() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    TracerControlApp().run()


if __name__ == "__main__":
    main()
