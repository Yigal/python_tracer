from __future__ import annotations

from pydantic import BaseModel, Field


class SetupRequest(BaseModel):
    git_url: str = Field(..., description="Git clone URL (https or git@)")
    debug: bool = Field(True, description="Full git history + Hunter debug env; shallow clone when false")
    command: str | None = Field(
        None,
        description="Optional default command to record in meta (e.g. python -m pytest)",
    )


class SetupResponse(BaseModel):
    deployment_id: str
    repo_path: str
    workspace_path: str
    debug: bool
    git_url: str
    message: str
