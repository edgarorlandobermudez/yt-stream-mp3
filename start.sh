#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "No encuentro uv. Instálalo desde https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

PYTHON_VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/.python-version")"
HOST="${YT_STREAM_MP3_HOST:-127.0.0.1}"
PORT="${YT_STREAM_MP3_PORT:-5000}"
RUN_DIR="$ROOT_DIR/.run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"
mkdir -p "$RUN_DIR"

if [[ -f "$PID_FILE" ]]; then
  OLD_PID="$(cat "$PID_FILE")"
  if [[ "$OLD_PID" =~ ^[0-9]+$ ]] && kill -0 "$OLD_PID" 2>/dev/null; then
    if ps -p "$OLD_PID" -o command= | grep -Fq "$ROOT_DIR/app.py"; then
      echo "yt-stream-mp3 ya está ejecutándose (PID $OLD_PID)."
      echo "URL: http://$HOST:$PORT"
      exit 0
    fi
    echo "El PID guardado no pertenece a yt-stream-mp3; no se detuvo ningún proceso." >&2
    exit 1
  fi
  rm -f "$PID_FILE"
fi

echo "Instalando Python $PYTHON_VERSION y las dependencias bloqueadas con uv..."
uv python install "$PYTHON_VERSION"
uv sync --locked --python "$PYTHON_VERSION"

python3 - "$ROOT_DIR" "$PID_FILE" "$LOG_FILE" "$HOST" "$PORT" "$PYTHON_VERSION" <<'PY'
import os
import subprocess
import sys
import time
from pathlib import Path

root, pid_file, log_file, host, port, python_version = sys.argv[1:]
root_path = Path(root)
log = open(log_file, "ab", buffering=0)
env = os.environ.copy()
env["YT_STREAM_MP3_HOST"] = host
env["YT_STREAM_MP3_PORT"] = port
env["YT_STREAM_MP3_BASE_PATH"] = ""
process = subprocess.Popen(
    ["uv", "run", "--locked", "--python", python_version,
     "python", str(root_path / "app.py")],
    cwd=root,
    env=env,
    stdin=subprocess.DEVNULL,
    stdout=log,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
Path(pid_file).write_text(f"{process.pid}\n", encoding="ascii")
time.sleep(1)
if process.poll() is not None:
    Path(pid_file).unlink(missing_ok=True)
    print(f"La aplicación no pudo iniciar. Revisa {log_file}.", file=sys.stderr)
    raise SystemExit(1)
print(f"yt-stream-mp3 iniciado (PID {process.pid})")
print(f"Abre: http://{host}:{port}")
print(f"Registro: {log_file}")
print("Para detenerlo: ./stop.sh")
PY
