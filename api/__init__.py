"""FastAPI application for python_tracer control."""
from __future__ import annotations

from fastapi import FastAPI

from api.routes import router

app = FastAPI(title="python_tracer control", version="1.0.0")
app.include_router(router)
