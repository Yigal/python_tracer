#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PORT="${PORT:-6010}"
PIDFILE="$ROOT/.server.pid"
LOGFILE="$ROOT/server.log"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

ensure_deps() {
  if ! python3 -c "import fastapi" 2>/dev/null; then
    echo "Installing Python dependencies..."
    python3 -m pip install -q -r "$ROOT/requirements.txt"
  fi
}

cmd_start() {
  if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "Server already running (PID $(cat "$PIDFILE"), port $PORT)"
    exit 1
  fi
  rm -f "$PIDFILE"
  ensure_deps
  echo "Starting FastAPI on 0.0.0.0:$PORT (log: $LOGFILE)"
  nohup python3 -m uvicorn api:app --host 0.0.0.0 --port "$PORT" >>"$LOGFILE" 2>&1 &
  echo $! >"$PIDFILE"
  sleep 0.3
  if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "Started PID $(cat "$PIDFILE")"
  else
    echo "Failed to start; see $LOGFILE"
    rm -f "$PIDFILE"
    exit 1
  fi
}

cmd_stop() {
  if [[ ! -f "$PIDFILE" ]]; then
    echo "Not running (no PID file)"
    return 0
  fi
  pid="$(cat "$PIDFILE")"
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    echo "Stopped PID $pid"
  else
    echo "Stale PID file; process $pid not running"
  fi
  rm -f "$PIDFILE"
}

cmd_status() {
  if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "Running PID $(cat "$PIDFILE") on port $PORT"
    exit 0
  fi
  echo "Not running"
  exit 1
}

case "${1:-}" in
  start) cmd_start ;;
  stop) cmd_stop ;;
  restart)
    cmd_stop 2>/dev/null || true
    cmd_start
    ;;
  status) cmd_status ;;
  *)
    echo "Usage: $0 {start|stop|restart|status}"
    echo "  PORT=$PORT (default 6010)"
    exit 1
    ;;
esac
