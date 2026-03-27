#!/usr/bin/env bash
# Clones GIT_URL, installs requirements.txt / editable pyproject (without tracing),
# then runs COMMAND with Hunter enabled (PYTHONHUNTER). Put only your app/test command
# in COMMAND — do not run pip here, or every Python subprocess will be traced.
set -euo pipefail

: "${GIT_URL:?Set GIT_URL to the git clone URL}"

REPO_DIR="${REPO_DIR:-/work/repo}"
TRACE_CSV="${TRACE_CSV:-/out/trace.csv}"
OUTPUT_DIR="$(dirname "${TRACE_CSV}")"
mkdir -p "${OUTPUT_DIR}"
rm -f "${TRACE_CSV}"

rm -rf "${REPO_DIR}"
git clone --depth "${GIT_DEPTH:-1}" "${GIT_URL}" "${REPO_DIR}"

export REPO_DIR
export TRACE_CSV
export TRACE_STDLIB="${TRACE_STDLIB:-}"
export TRACE_ALL_EVENTS="${TRACE_ALL_EVENTS:-}"

cd "${REPO_DIR}"

# Do not trace pip/setup — PYTHONHUNTER would instrument every Python subprocess.
unset PYTHONHUNTER
if [[ -f requirements.txt ]]; then
  pip install --no-cache-dir -r requirements.txt
fi
if [[ -f pyproject.toml ]]; then
  pip install --no-cache-dir -e . 2>/dev/null || true
fi

# Hunter auto-embed (hunter.pth) for the traced command only.
export PYTHONPATH="/opt/tracer${PYTHONPATH:+:${PYTHONPATH}}"
export PYTHONHUNTER='action=__import__("hunter_csv").csv_action'

: "${COMMAND:?Set COMMAND to a shell string that runs your project (e.g. python -m pytest or python main.py)}"

exec bash -c "${COMMAND}"
