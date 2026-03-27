from __future__ import annotations

import json
import shutil
import threading
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from config import HUNTER_CSV, WORKSPACE_ROOT

from .models import SetupRequest, SetupResponse
from .services import clone_repo, install_dependencies, write_debug_env

_setup_lock = threading.Lock()
router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/setup", response_model=SetupResponse)
def setup(body: SetupRequest) -> SetupResponse:
    if not HUNTER_CSV.is_file():
        raise HTTPException(status_code=500, detail="tracer/hunter_csv.py is missing")

    url = body.git_url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="git_url is required")

    with _setup_lock:
        deployment_id = str(uuid4())
        workspace = WORKSPACE_ROOT / deployment_id
        repo_dir = workspace / "repo"

        try:
            WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
            workspace.mkdir(parents=True, exist_ok=True)
            clone_repo(url, repo_dir, shallow=not body.debug)

            install_dependencies(repo_dir)

            meta: dict = {
                "deployment_id": deployment_id,
                "git_url": url,
                "debug": body.debug,
                "command": body.command,
                "repo_path": str(repo_dir.resolve()),
            }
            debug_env_path = None
            if body.debug:
                debug_env_path = write_debug_env(workspace, repo_dir)
                meta["debug_env"] = str(debug_env_path.resolve())

            (workspace / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

            msg = "Repository cloned and dependencies installed."
            if body.debug and debug_env_path:
                msg += f" Source {debug_env_path.name} then run your app (Hunter line trace to TRACE_CSV)."

            return SetupResponse(
                deployment_id=deployment_id,
                repo_path=str(repo_dir.resolve()),
                workspace_path=str(workspace.resolve()),
                debug=body.debug,
                git_url=url,
                message=msg,
            )
        except Exception as exc:
            if workspace.exists():
                shutil.rmtree(workspace, ignore_errors=True)
            raise HTTPException(status_code=500, detail=str(exc)) from exc
