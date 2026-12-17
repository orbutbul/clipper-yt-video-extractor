"""Native host: the extension sends a clip, this script runs yt-dlp."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST_DIR = Path(__file__).resolve().parent
JOB_FILE = HOST_DIR / "job.json"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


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


def taskkill(pid: int) -> None:
    if pid <= 0:
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            timeout=8,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def helper_pids() -> list[int]:
    marker = str(ROOT).lower()
    self_pid = os.getpid()
    script = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -match '^(ffmpeg|yt-dlp|python|pythonw)\\.exe$' } | "
        "Select-Object ProcessId, Name, CommandLine | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    raw = (result.stdout or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    pids: list[int] = []
    for item in data:
        try:
            pid = int(item.get("ProcessId") or 0)
        except (TypeError, ValueError):
            continue
        cmd = str(item.get("CommandLine") or "").lower()
        if pid <= 0 or pid == self_pid or marker not in cmd:
            continue
        if "host.py" in cmd or "host-launcher" in cmd:
            continue
        if (
            "server.py" in cmd
            or "yt_dlp" in cmd
            or "yt-dlp" in cmd
            or "ffmpeg" in cmd
            or "\\_work\\" in cmd
        ):
            pids.append(pid)
    return pids


def read_job() -> dict | None:
    try:
        data = json.loads(JOB_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def write_job(payload: dict) -> None:
    try:
        JOB_FILE.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass


def stop_download() -> None:
    for pid in helper_pids():
        taskkill(pid)
    job = read_job()
    if job and job.get("status") == "running":
        job["status"] = "error"
        job["error"] = "Stopped."
        job["progress_text"] = "Stopped."
        for clip in job.get("clips") or []:
            if clip.get("state") in {"queued", "downloading", "saving"}:
                clip["state"] = "error"
                clip["message"] = "Stopped."
        write_job(job)


def start_job(clips: list) -> dict:
    stop_download()
    job_id = uuid.uuid4().hex[:12]
    request = {"id": job_id, "clips": clips}
    request_path = HOST_DIR / f"job-{job_id}.json"
    request_path.write_text(json.dumps(request), encoding="utf-8")
    write_job(
        {
            "id": job_id,
            "status": "running",
            "error": "",
            "clips": [{"name": "", "state": "queued", "message": "Starting download…", "path": ""}],
            "log": [],
            "progress": 0,
            "progress_text": "Starting download…",
        }
    )
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = str(pythonw if pythonw.exists() else exe)
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW
    flags |= getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    log_path = HOST_DIR / "server.log"
    log = open(log_path, "a", encoding="utf-8")
    subprocess.Popen(
        [launcher, str(ROOT / "server.py"), "--job", str(request_path)],
        cwd=str(ROOT),
        creationflags=flags,
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
    )
    return {"ok": True, "id": job_id}


def exists_payload(message: dict) -> dict:
    sys.path.insert(0, str(ROOT))
    import server

    folder = server.resolve_folder(str(message.get("folder") or ""))
    name = str(message.get("name") or "").strip()
    kind = str(message.get("format") or "mp4").lower()
    if kind not in server.KNOWN_FORMATS:
        raise ValueError("Format must be mp4.")
    if not name:
        return {"ok": True, "exists": False, "path": ""}
    path = server.destination_for(folder, name, kind)
    return {"ok": True, "exists": path.exists(), "path": str(path)}


def browse_payload(message: dict) -> dict:
    initial = str(message.get("folder") or "")
    chosen = subprocess.run(
        [sys.executable, str(ROOT / "server.py"), "--browse", initial],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
    )
    if chosen.returncode != 0:
        raise RuntimeError((chosen.stderr or "Couldn't open the folder menu.").strip())
    picked = chosen.stdout.strip()
    if picked:
        try:
            (HOST_DIR / "last_folder.txt").write_text(picked, encoding="utf-8")
        except OSError:
            pass
    return {"ok": True, "path": picked}


def handle(message: dict) -> dict:
    action = str(message.get("action") or "ping")
    if action in {"status", "ping", "ensure", "on"}:
        job = read_job()
        return {
            "ok": True,
            "ready": True,
            "running": bool(job and job.get("status") == "running"),
        }
    if action in {"off", "refresh"}:
        stop_download()
        return {"ok": True, "ready": True, "running": False}
    if action == "save":
        clip = message.get("clip")
        clips = message.get("clips")
        if isinstance(clips, list) and clips:
            payload = clips
        elif isinstance(clip, dict):
            payload = [clip]
        else:
            return {"ok": False, "error": "No clip to save."}
        return start_job(payload)
    if action == "job":
        job = read_job()
        if not job:
            return {"ok": False, "error": "That download is no longer here."}
        wanted = str(message.get("id") or "")
        if wanted and job.get("id") != wanted:
            return {"ok": False, "error": "That download is no longer here."}
        return {"ok": True, **job}
    if action == "exists":
        return exists_payload(message)
    if action == "browse":
        return browse_payload(message)
    return {"ok": False, "error": f"Unknown helper action {action}."}


def main() -> None:
    message = read_message()
    if not isinstance(message, dict):
        send_message({"ok": False, "error": "Clipper didn't receive a start request."})
        return
    try:
        send_message(handle(message))
    except (OSError, subprocess.TimeoutExpired, ValueError, RuntimeError) as error:
        send_message({"ok": False, "error": str(error)})


if __name__ == "__main__":
    main()
