"""Native host: the extension sends a clip, this script runs yt-dlp."""

from __future__ import annotations

import json
import os
import signal
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clipper_paths import app_root, frozen, host_dir

ROOT = app_root()
HOST_DIR = host_dir()
JOB_FILE = HOST_DIR / "job.json"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def token_file() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    return base / "Clipper" / "agent.token"


def read_agent_token() -> str:
    path = token_file()
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
# True opens a console for the download script. Set this to False to hide it again.
SHOW_DOWNLOAD_CONSOLE = True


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
    if os.name != "nt":
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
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
    rows: list[tuple[int, str]] = []
    if os.name == "nt":
        script = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match '^(ffmpeg|yt-dlp|python|pythonw|Clipper)\\.exe$' } | "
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
        for item in data:
            try:
                pid = int(item.get("ProcessId") or 0)
            except (TypeError, ValueError):
                continue
            rows.append((pid, str(item.get("CommandLine") or "")))
    else:
        try:
            result = subprocess.run(
                ["ps", "-ax", "-o", "pid=,command="],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=6,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        for line in (result.stdout or "").splitlines():
            text = line.strip()
            if not text:
                continue
            pid_text, _, cmd = text.partition(" ")
            try:
                pid = int(pid_text)
            except ValueError:
                continue
            rows.append((pid, cmd))
    pids: list[int] = []
    for pid, command in rows:
        cmd = command.lower()
        if pid <= 0 or pid == self_pid or marker not in cmd:
            continue
        if "host.py" in cmd or "host-launcher" in cmd or "clipper-host" in cmd:
            continue
        if "clipper.exe" in cmd and "--job" not in cmd:
            continue
        if (
            "server.py" in cmd
            or "--job" in cmd
            or "yt_dlp" in cmd
            or "yt-dlp" in cmd
            or "ffmpeg" in cmd
            or "\\_work\\" in cmd
            or "/_work/" in cmd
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
    console_python = exe if exe.name.lower() != "pythonw.exe" else exe.with_name("python.exe")
    new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    job_command = (
        [str(ROOT / "Clipper.exe"), "--job", str(request_path)]
        if frozen()
        else [str(exe), str(ROOT / "server.py"), "--job", str(request_path)]
    )
    if os.name != "nt":
        log_path = HOST_DIR / "server.log"
        log = open(log_path, "a", encoding="utf-8")
        subprocess.Popen(
            job_command,
            cwd=str(ROOT),
            start_new_session=True,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
        return {"ok": True, "id": job_id}
    if frozen():
        command = [str(ROOT / "Clipper.exe"), "--job", str(request_path)]
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW
        flags |= getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
        if SHOW_DOWNLOAD_CONSOLE and new_console:
            command.append("--console")
            flags = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | subprocess.CREATE_NEW_PROCESS_GROUP
                | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
            )
        log_path = HOST_DIR / "server.log"
        log = open(log_path, "a", encoding="utf-8")
        subprocess.Popen(
            command,
            cwd=str(ROOT),
            creationflags=flags,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
        return {"ok": True, "id": job_id}
    if SHOW_DOWNLOAD_CONSOLE and new_console:
        launcher = str(console_python if console_python.exists() else exe)
        opener = str(pythonw if pythonw.exists() else exe)
        # Same breakaway launch as the folder picker. The opener, not this
        # process, creates the console, so Firefox's pipes stay intact.
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
        )
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 1
        subprocess.Popen(
            [opener, str(HOST_DIR / "open_console.py"), launcher, str(ROOT / "server.py"), str(request_path)],
            cwd=str(ROOT),
            creationflags=flags,
            startupinfo=startup,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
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
        raise ValueError("Format must be mp4 or mp3.")
    if not name:
        return {"ok": True, "exists": False, "path": ""}
    path = server.destination_for(folder, name, kind)
    return {"ok": True, "exists": path.exists(), "path": str(path)}


def pick_folder(initial: str) -> str:
    start = Path(initial.strip().strip('"')) if initial.strip() else Path.home() / "Downloads"
    if start.is_file() or not start.exists():
        start = start.parent if start.parent.exists() else Path.home() / "Downloads"
    result_path = HOST_DIR / f"browse-{uuid.uuid4().hex}.txt"
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = str(pythonw if pythonw.exists() else exe)
    flags = 0
    startup = None
    popen_kwargs: dict = {
        "cwd": str(ROOT),
        "close_fds": True,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        flags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 1
        popen_kwargs["creationflags"] = flags
        popen_kwargs["startupinfo"] = startup
    else:
        popen_kwargs["start_new_session"] = True
    try:
        picker = (
            [str(ROOT / "Clipper.exe"), "--pick-folder", str(start), str(result_path)]
            if frozen()
            else [launcher, str(HOST_DIR / "pick_folder.py"), str(start), str(result_path)]
        )
        proc = subprocess.Popen(
            picker,
            **popen_kwargs,
        )
        deadline = time.time() + 300
        while time.time() < deadline:
            if result_path.exists():
                break
            if proc.poll() is not None:
                time.sleep(0.2)
                break
            time.sleep(0.15)
    finally:
        picked = ""
        if result_path.exists():
            try:
                picked = result_path.read_text(encoding="utf-8").strip()
            except OSError:
                picked = ""
            try:
                result_path.unlink()
            except OSError:
                pass
    return picked


def browse_payload(message: dict) -> dict:
    picked = pick_folder(str(message.get("folder") or ""))
    if picked:
        try:
            (HOST_DIR / "last_folder.txt").write_text(picked, encoding="utf-8")
        except OSError:
            pass
    return {"ok": True, "path": picked}


def reveal_payload(message: dict) -> dict:
    raw = str(message.get("path") or "").strip().strip('"')
    if not raw:
        raise ValueError("No file to open.")
    target = Path(raw)
    if sys.platform == "darwin":
        if target.is_file():
            subprocess.Popen(["open", "-R", str(target)])
            return {"ok": True}
        folder = target if target.is_dir() else target.parent
        if not folder.exists():
            raise ValueError("That file is gone.")
        subprocess.Popen(["open", str(folder)])
        return {"ok": True}
    if target.is_file():
        subprocess.Popen(["explorer", f"/select,{target}"], creationflags=NO_WINDOW)
        return {"ok": True}
    folder = target if target.is_dir() else target.parent
    if not folder.exists():
        raise ValueError("That file is gone.")
    subprocess.Popen(["explorer", str(folder)], creationflags=NO_WINDOW)
    return {"ok": True}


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
    if action == "reveal":
        return reveal_payload(message)
    if action == "token":
        token = read_agent_token()
        if not token:
            return {"ok": False, "error": "Clipper isn't running on this computer."}
        return {"ok": True, "token": token}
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
