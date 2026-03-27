from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from config import TRACER_DIR


def run_cmd(cmd: list[str], *, cwd: Path | None = None, env: dict | None = None) -> None:
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip() or f"exit {r.returncode}"
        raise RuntimeError(err)


def clone_repo(git_url: str, dest: Path, *, shallow: bool) -> None:
    if dest.exists():
        raise RuntimeError(f"destination already exists: {dest}")
    clone_cmd = ["git", "clone"]
    if shallow:
        clone_cmd += ["--depth", "1"]
    clone_cmd += [git_url, str(dest)]
    run_cmd(clone_cmd)


def install_dependencies(repo_dir: Path) -> None:
    env = os.environ.copy()
    env.pop("PYTHONHUNTER", None)
    if (repo_dir / "requirements.txt").is_file():
        run_cmd(
            [sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"],
            cwd=repo_dir,
            env=env,
        )
    if (repo_dir / "pyproject.toml").is_file():
        try:
            run_cmd([sys.executable, "-m", "pip", "install", "--no-cache-dir", "-e", "."], cwd=repo_dir, env=env)
        except RuntimeError:
            pass


def write_debug_env(workspace: Path, repo_dir: Path) -> Path:
    tracer_dir = str(TRACER_DIR)
    trace_csv = workspace / "trace.csv"
    lines = [
        f"export REPO_DIR={shlex.quote(str(repo_dir.resolve()))}",
        f"export TRACE_CSV={shlex.quote(str(trace_csv.resolve()))}",
        f"export PYTHONPATH={shlex.quote(tracer_dir)}:${{PYTHONPATH:-}}",
        "export PYTHONHUNTER='action=__import__(\"hunter_csv\").csv_action'",
        "",
    ]
    out = workspace / "debug.env"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
