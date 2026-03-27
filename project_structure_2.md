# Project structure (v2)

**Status:** This layout is implemented in the repository (as of the refactor that added `config.py`, split `api/`, and `server.sh` / `app.sh`).

## Problems with the previous layout

1. **`api/main.py` is monolithic** — models, route handlers, git clone logic, pip install logic, and `debug.env` generation all live in one 135-line file.
2. **No shared config** — the port `6010`, workspace root, and tracer path are defined independently in `api/main.py`, `tui/app.py`, and `start.sh`.
3. **Shell scripts are ambiguous** — `start.sh` controls the API server; `start_app.sh` launches the TUI. Neither name tells you which is which at a glance.
4. **`tui/__init__.py` is vestigial** — only holds a docstring; `__main__.py` imports directly from `tui.app`.

---

## Proposed layout

```text
python_tracer/
│
├── .gitignore                     # git-ignored runtime artifacts
├── .dockerignore                  # docker build exclusions
├── requirements.txt               # all Python deps (fastapi, uvicorn, textual, httpx)
│
├── config.py                      # shared constants: PORT, WORKSPACE_ROOT, TRACER_DIR
│
├── api/                           # ── FastAPI server ──
│   ├── __init__.py                # creates and exports `app`
│   ├── models.py                  # Pydantic request/response schemas
│   ├── routes.py                  # GET /health, POST /setup
│   └── services.py                # git clone, pip install, debug.env writer
│
├── tracer/                        # ── Hunter CSV tracer (standalone) ──
│   ├── csv_schema.json            # single source of truth for CSV columns
│   └── hunter_csv.py              # PYTHONHUNTER csv_action()
│
├── tui/                           # ── Textual terminal UI ──
│   ├── __init__.py                # empty package marker
│   ├── __main__.py                # `python -m tui` entrypoint
│   └── app.py                     # TracerControlApp
│
├── docker/                        # ── Docker standalone tracer ──
│   ├── Dockerfile                 # image: python 3.12 + git + hunter
│   └── entrypoint.sh              # container: clone → pip → PYTHONHUNTER → exec COMMAND
│
├── server.sh                      # start / stop / restart / status the API (port 6010)
└── app.sh                         # launch the Textual TUI
```

Runtime (git-ignored):

```text
├── data/workspaces/<uuid>/        # created by POST /setup
├── .server.pid                    # written by server.sh
└── server.log                     # uvicorn output
```

---

## File-by-file reference

### `config.py`

Shared constants read once from environment with defaults. Every other module imports from here instead of computing its own.

| Symbol | Purpose |
|--------|---------|
| `PORT` | API listen port (default `6010`). |
| `PROJECT_ROOT` | Absolute path to the repo root. |
| `TRACER_DIR` | Absolute path to `tracer/` (for `debug.env` and existence checks). |
| `WORKSPACE_ROOT` | Base directory for deployment workspaces (`data/workspaces`). |

---

### `api/__init__.py`

| Symbol | Purpose |
|--------|---------|
| `app` | The FastAPI application instance; imports routes to register them. |

---

### `api/models.py`

| Symbol | Purpose |
|--------|---------|
| `SetupRequest` | Pydantic model: `git_url`, `debug`, optional `command`. |
| `SetupResponse` | Pydantic model: `deployment_id`, `repo_path`, `workspace_path`, `debug`, `git_url`, `message`. |

---

### `api/routes.py`

| Symbol | Purpose |
|--------|---------|
| `health()` | `GET /health` — returns `{"status": "ok"}`. |
| `setup()` | `POST /setup` — clones repo, installs deps, writes meta/debug env, returns `SetupResponse`. |

---

### `api/services.py`

| Symbol | Purpose |
|--------|---------|
| `run_cmd()` | Execute a subprocess; raise `RuntimeError` on non-zero exit. |
| `clone_repo()` | `git clone` a URL into a target directory (full or shallow). |
| `install_dependencies()` | Install `requirements.txt` / editable `pyproject.toml` without `PYTHONHUNTER`. |
| `write_debug_env()` | Write a `debug.env` file with `REPO_DIR`, `TRACE_CSV`, `PYTHONPATH`, `PYTHONHUNTER` exports. |

---

### `tracer/csv_schema.json`

| Field | Purpose |
|-------|---------|
| `version` | Schema version number. |
| `columns[].name` | CSV column name (determines header order). |
| `columns[].description` | Human-readable explanation of the column. |

Current columns: `local_host_time`, `epoch_time`, `python_file`, `line_number`, `input_variables`, `output_variables`.

---

### `tracer/hunter_csv.py`

Standalone module — loaded at runtime inside traced processes via `PYTHONHUNTER`. Has **no dependency** on `api/`, `tui/`, or `config.py`.

| Symbol | Purpose |
|--------|---------|
| `FIELDNAMES` | Tuple of CSV column names loaded from `csv_schema.json`. |
| `csv_action()` | Hunter action callback: filter event → snapshot locals → write one CSV row. |

Internal helpers (private):

| Symbol | Purpose |
|--------|---------|
| `_load_fieldnames()` | Parse `csv_schema.json` into column-name tuple. |
| `_ensure_writer()` | Lazily open CSV file and create `DictWriter`; write header if empty. |
| `_under_repo()` | Check whether a file path is under `REPO_DIR`. |
| `_should_emit()` | Decide if a Hunter event passes the kind + path filters. |
| `_locals_snapshot()` | Copy `event.locals` or `frame.f_locals` as a dict. |
| `_format_input_variables()` | Serialize local variables to a truncated `k=repr(v)` string. |
| `_format_output_variables()` | Serialize the return value on `return` events. |
| `_row_dict()` | Build one CSV row dict from a detached event + variable strings. |
| `_flush_on_exit()` | `atexit` handler to flush the CSV file. |

---

### `tui/__main__.py`

| Symbol | Purpose |
|--------|---------|
| *(module)* | Entrypoint for `python -m tui`; calls `main()`. |

---

### `tui/app.py`

| Symbol | Purpose |
|--------|---------|
| `TracerControlApp` | Textual `App` — terminal UI for the API server. |
| `main()` | Set `sys.path` and run `TracerControlApp`. |

`TracerControlApp` public interface:

| Method | Purpose |
|--------|---------|
| `compose()` | Build the widget tree: buttons, inputs, checkbox, log pane. |
| `on_mount()` | Focus the URL input and auto-start the API server. |
| `bootstrap_server()` | Worker: run `server.sh start` then poll `/health`. |
| `on_start()` | Button handler: start server. |
| `on_stop()` | Button handler: stop server. |
| `on_health()` | Button handler: `GET /health`. |
| `on_setup()` | Button handler: read form fields and `POST /setup`. |
| `action_focus_setup()` | Keybinding `s`: focus the Git URL input. |

---

### `server.sh` *(renamed from `start.sh`)*

| Command | Purpose |
|---------|---------|
| `server.sh start` | Install deps if needed, launch uvicorn in background, write `.server.pid`. |
| `server.sh stop` | Kill the process in `.server.pid`. |
| `server.sh restart` | Stop then start. |
| `server.sh status` | Print whether the API is running. |

---

### `app.sh` *(renamed from `start_app.sh`)*

| Command | Purpose |
|---------|---------|
| `app.sh` | Install deps if needed, run `python -m tui`. |

---

### `docker/Dockerfile`

| Layer | Purpose |
|-------|---------|
| `FROM python:3.12-slim` | Base image. |
| `apt-get install git` | Git for cloning repos inside the container. |
| `pip install hunter` | Hunter tracing library. |
| `COPY tracer/*` | Copy `hunter_csv.py` + `csv_schema.json` to `/opt/tracer/`. |
| `COPY docker/entrypoint.sh` | Container entrypoint script. |
| `ENTRYPOINT` | Runs `entrypoint.sh`. |

---

### `docker/entrypoint.sh`

| Phase | Purpose |
|-------|---------|
| Clone | `git clone GIT_URL` into `REPO_DIR`. |
| Install | `pip install` from `requirements.txt` / `pyproject.toml` **without** `PYTHONHUNTER`. |
| Trace | Set `PYTHONHUNTER` + `PYTHONPATH` so child Python processes emit CSV. |
| Exec | `exec bash -c "$COMMAND"`. |

---

## What changes vs. current

| Current | Proposed | Why |
|---------|----------|-----|
| `api/main.py` (135 lines, everything) | `api/__init__.py` + `models.py` + `routes.py` + `services.py` | Separate request schemas, HTTP handlers, and git/pip logic. |
| Port/path constants duplicated in 3 files | `config.py` imported by `api/` and `tui/` | Single source of truth; `tracer/` stays independent. |
| `start.sh` | `server.sh` | Name says what it controls (the server). |
| `start_app.sh` | `app.sh` | Name says what it launches (the app/TUI). |
| `tui/__init__.py` (docstring only) | `tui/__init__.py` (empty) | No functional change; kept as package marker. |

`tracer/` and `docker/` are **unchanged** — they are already well scoped.

---

## Dependency graph

```text
app.sh ──► python -m tui
             └─► tui/app.py
                   ├─► config.py (PORT)
                   └─► server.sh start/stop (subprocess)

server.sh ──► uvicorn api:app
                └─► api/__init__.py
                      ├─► api/routes.py ──► api/services.py
                      ├─► api/models.py
                      └─► config.py (WORKSPACE_ROOT, TRACER_DIR)

docker/entrypoint.sh ──► git clone + pip install
                           └─► PYTHONHUNTER=csv_action
                                 └─► tracer/hunter_csv.py ──► tracer/csv_schema.json
```

`tracer/` has **zero imports** from `api/`, `tui/`, or `config.py` — it runs inside traced processes (or Docker containers) where only Hunter and the stdlib exist.
