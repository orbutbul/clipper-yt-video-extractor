"""Starts the local Clipper server when the browser extension asks."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import clipper_log  # noqa: E402
HEALTH = "http://127.0.0.1:8765/api/health"
PID_FILE = Path(__file__).resolve().parent / "server.pid"


def read_message() -> dict | None:
    raw = sys.stdin.buffer.read(4)
    if len(raw) < 4:
        return None
    length = struct.unpack("<I", raw)[0]
    if length > 1_000_000:
        return None
    return json.loads(sys.stdin.buffer.read(length).decode("utf-8"))


def send_message(payload: dict) -> None:
    encoded = json.dumps(payload).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("<I", len(encoded)))
    sys.stdout.buffer.write(encoded)
    sys.stdout.buffer.flush()


def healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=0.6) as response:
            return response.status == 200
    except Exception:
        return False


def start_server() -> None:
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = str(pythonw if pythonw.exists() else exe)
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    breakaway = base | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    log_path = Path(__file__).resolve().parent / "server.log"
    last_error: OSError | None = None
    for flags in (breakaway, base):
        log = open(log_path, "a", encoding="utf-8")
        try:
            subprocess.Popen(
                [launcher, str(ROOT / "server.py"), "--standby"],
                cwd=str(ROOT),
                creationflags=flags,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
            )
            return
        except OSError as error:
            last_error = error
            log.close()
    if last_error:
        raise last_error


def listening_pids() -> list[int]:
    pids: list[int] = []
    try:
        text = PID_FILE.read_text(encoding="utf-8").strip()
        if text.isdigit():
            pids.append(int(text))
    except OSError:
        pass
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return pids
    for line in result.stdout.splitlines():
        if ":8765" not in line or "LISTENING" not in line.upper():
            continue
        parts = line.split()
        if parts and parts[-1].isdigit():
            pid = int(parts[-1])
            if pid not in pids:
                pids.append(pid)
    return pids


def ask_server_to_stop() -> None:
    try:
        urllib.request.urlopen("http://127.0.0.1:8765/api/shutdown", timeout=0.4)
    except Exception:
        pass


def stop_server() -> None:
    ask_server_to_stop()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for pid in listening_pids():
        if pid <= 0:
            continue
        try:
            subprocess.Popen(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except OSError:
            pass
    try:
        PID_FILE.unlink(missing_ok=True)
    except TypeError:
        if PID_FILE.exists():
            PID_FILE.unlink()


def main() -> None:
    message = read_message()
    if not isinstance(message, dict):
        send_message({"ok": False, "error": "Clipper didn't receive a start request."})
        return
    action = str(message.get("action") or "ensure")
    clipper_log.write("host", f"native action={action}")
    try:
        if action == "status":
            send_message({"ok": True, "running": healthy()})
            return
        if action == "off":
            stop_server()
            clipper_log.write("host", "stopped")
            send_message({"ok": True, "running": False})
            return
        if action == "refresh":
            stop_server()
            clipper_log.write("host", "stopped for refresh")
            time.sleep(0.4)
            start_server()
            clipper_log.write("host", "started after refresh")
            send_message({"ok": True, "running": healthy()})
            return
        if not healthy():
            start_server()
            clipper_log.write("host", "started ensure")
        send_message({"ok": True, "running": True})
    except (OSError, subprocess.TimeoutExpired) as error:
        clipper_log.write("host", f"error {error}")
        send_message({"ok": False, "running": healthy(), "error": str(error)})


if __name__ == "__main__":
    main()
