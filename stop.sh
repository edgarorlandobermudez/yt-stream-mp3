#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT_DIR/.run/app.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "yt-stream-mp3 no está iniciado mediante ./start.sh."
  exit 0
fi

APP_PID="$(cat "$PID_FILE")"
if [[ ! "$APP_PID" =~ ^[0-9]+$ ]]; then
  echo "El archivo PID no es válido; no se detuvo ningún proceso." >&2
  exit 1
fi

python3 - "$ROOT_DIR" "$PID_FILE" "$APP_PID" <<'PY'
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

root, pid_file, pid_text = sys.argv[1:]
pid = int(pid_text)
pid_path = Path(pid_file)
command = subprocess.run(
    ["ps", "-p", str(pid), "-o", "command="],
    check=False,
    capture_output=True,
    text=True,
).stdout.strip()
if not command or str(Path(root) / "app.py") not in command:
    print("El PID guardado no pertenece a esta aplicación; no se detuvo ningún proceso.", file=sys.stderr)
    raise SystemExit(1)

try:
    os.killpg(pid, signal.SIGTERM)
except ProcessLookupError:
    pid_path.unlink(missing_ok=True)
    print("La aplicación ya se había detenido.")
    raise SystemExit(0)

deadline = time.monotonic() + 8
while time.monotonic() < deadline:
    alive = subprocess.run(
        ["ps", "-p", str(pid), "-o", "pid="],
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not alive:
        pid_path.unlink(missing_ok=True)
        print("yt-stream-mp3 detenido.")
        raise SystemExit(0)
    time.sleep(0.25)

print(f"Se solicitó detener la aplicación; el proceso sigue cerrando (PID {pid}).")
PY
