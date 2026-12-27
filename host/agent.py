"""Clipper on this computer. The browser add-on sends the clip; this program downloads it."""

from __future__ import annotations

import hmac
import importlib.util
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clipper_paths import frozen, ui_dist
import runtime

ROOT = runtime.install_root()
HOST_DIR = runtime.state_dir()
HOST_CODE = ROOT / "host"
ADDRESS = ("127.0.0.1", 8734)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import browser_setup
import server
UI_DIST = ui_dist()
UI_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json",
    ".woff2": "font/woff2",
    ".map": "application/json",
}
_phase = {"id": "", "since": 0.0}
ui_window = None
_download_log = None
_pick_lock = threading.Lock()
# The download runs behind the window. Set this True to show its console again.
SHOW_DOWNLOAD_WINDOW = False
API_TOKEN = ""
TOKEN_HEADER = "X-Clipper-Token"
TOKEN_COOKIE = "clipper_token"

spec = importlib.util.spec_from_file_location("clipper_native_host", runtime.resource("host", "host.py"))
native = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(native)


queue_lock = threading.Lock()
pending: list[dict] = []
current: dict | None = None
worker_started = False
history: list[dict] | None = None
last_card: dict = {}
HISTORY_FILE = HOST_DIR / "history.json"
pause_gate = threading.Event()
pause_gate.set()
held_id: str | None = None
active_download: subprocess.Popen | None = None


def clip_facts(payload: list) -> dict:
    clip = payload[0] if payload else {}
    part = (clip.get("parts") or [{}])[0] or {}
    if not isinstance(part, dict):
        part = {}
    name = str(part.get("name") or "").strip() or str(clip.get("videoTitle") or "").strip() or "Clip"
    return {
        "name": name,
        "title": str(clip.get("videoTitle") or "").strip() or name,
        "start": str(part.get("start") or ""),
        "end": str(part.get("end") or ""),
        "folder": str(clip.get("folder") or ""),
    }


def clip_label(payload: list) -> str:
    return clip_facts(payload)["name"]


def save_folder(raw: str) -> Path:
    text = str(raw or "").strip().strip('"')
    if not text:
        return server.CLIP_DIR
    path = Path(text)
    if not path.is_absolute():
        path = server.DOWNLOADS / path
    return path


def name_stem(name: str) -> str:
    return Path(server.safe_name(name or "clip", "mp4")).stem.casefold()


def folder_key(raw: str) -> str:
    try:
        return str(save_folder(raw).resolve()).casefold()
    except OSError:
        return str(save_folder(raw)).casefold()


def taken_file(folder: Path, stem: str) -> Path | None:
    if not folder.is_dir():
        return None
    try:
        entries = list(folder.iterdir())
    except OSError:
        return None
    for path in entries:
        if path.is_file() and path.stem.casefold() == stem:
            return path
    return None


def queued_name(folder: str, stem: str, skip_id: str = "") -> bool:
    items = list(pending)
    if current is not None:
        items.append(current)
    for item in items:
        if skip_id and item.get("id") == skip_id:
            continue
        if folder_key(str(item.get("folder") or "")) == folder_key(folder) and name_stem(str(item.get("name") or "")) == stem:
            return True
    return False


def name_conflict(folder: str, name: str, skip_id: str = "") -> dict | None:
    stem = name_stem(name)
    existing = taken_file(save_folder(folder), stem)
    if existing is not None:
        return {
            "ok": False,
            "code": "name_taken",
            "name": name,
            "path": str(existing),
            "error": f"{existing.name} is already in that folder. Choose a different name.",
        }
    if queued_name(folder, stem, skip_id):
        return {
            "ok": False,
            "code": "name_taken",
            "name": name,
            "path": "",
            "error": f"A clip named {name} is already waiting to be saved. Choose a different name.",
        }
    return None


def held_item() -> dict | None:
    if not held_id:
        return None
    if current is not None and current.get("id") == held_id:
        return current
    for item in pending:
        if item.get("id") == held_id:
            return item
    return None


def halt_for_name(item: dict, conflict: dict) -> dict:
    global held_id
    held_id = str(item.get("id") or "")
    item["waiting_name"] = True
    pause_gate.clear()
    proc = active_download
    if proc is not None and proc.poll() is None:
        proc.terminate()
    native.write_job(
        {
            "id": held_id,
            "status": "running",
            "error": "",
            "clips": [{"name": item.get("name") or "Clip", "state": "queued", "message": "Waiting for a new name", "path": ""}],
            "log": [],
            "progress": 0,
            "progress_text": "Waiting for a new name",
        }
    )
    reply = dict(conflict)
    reply["id"] = held_id
    reply["waiting"] = True
    return reply


def resume_queue() -> None:
    global held_id
    held_id = None
    pause_gate.set()


def apply_save_name(job_id: str, name: str) -> dict:
    value = str(name or "").strip()
    if not job_id or not value:
        return {"ok": False, "error": "Enter a name for the clip."}
    with queue_lock:
        item = held_item()
        if item is None or item.get("id") != job_id:
            return {"ok": False, "error": "That save is no longer waiting for a name."}
        conflict = name_conflict(str(item.get("folder") or ""), value, job_id)
        if conflict:
            set_part_name(item, value)
            return halt_for_name(item, conflict)
        set_part_name(item, value)
        item["waiting_name"] = False
        resume_queue()
    return {"ok": True, "id": job_id, "name": value}


def cancel_save_name(job_id: str) -> dict:
    global current
    with queue_lock:
        item = held_item()
        if item is None or item.get("id") != job_id:
            resume_queue()
            return {"ok": True, "id": job_id}
        pending[:] = [row for row in pending if row.get("id") != job_id]
        if current is not None and current.get("id") == job_id:
            current = None
        resume_queue()
    native.write_job(
        {
            "id": job_id,
            "status": "error",
            "error": "The clip wasn't saved.",
            "clips": [{"name": item.get("name") or "Clip", "state": "error", "message": "The clip wasn't saved.", "path": ""}],
            "log": [],
            "progress": 0,
            "progress_text": "The clip wasn't saved.",
        }
    )
    return {"ok": True, "id": job_id}


def marks_text(start: str, end: str) -> str:
    if start and end:
        return f"{start} – {end}"
    return start or end or ""


def ensure_history_file() -> Path:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not HISTORY_FILE.is_file():
        HISTORY_FILE.write_text("[]\n", encoding="utf-8")
    return HISTORY_FILE


def load_history() -> list[dict]:
    global history
    if history is not None:
        return history
    try:
        ensure_history_file()
        loaded = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        history = loaded if isinstance(loaded, list) else []
    except (OSError, json.JSONDecodeError):
        history = []
        try:
            ensure_history_file()
        except OSError:
            pass
    return history


def save_history() -> None:
    if history is None:
        return
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(history[:40], indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Clipper could not write {HISTORY_FILE}: {error}", file=sys.stderr)


def set_part_name(item: dict, name: str) -> None:
    item["name"] = name
    item["label"] = name
    for clip in item.get("payload") or []:
        parts = clip.get("parts") or []
        if parts and isinstance(parts[0], dict):
            parts[0]["name"] = name


def set_folder(item: dict, folder: str) -> None:
    item["folder"] = folder
    for clip in item.get("payload") or []:
        clip["folder"] = folder


def place_file(path: str, folder: str) -> str:
    source = Path(path)
    dest_dir = Path(folder)
    if not folder or not source.is_file():
        return path
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / source.name
    number = 2
    while dest.exists() and dest.resolve() != source.resolve():
        dest = dest_dir / f"{source.stem} {number}{source.suffix}"
        number += 1
    if dest.resolve() != source.resolve():
        shutil.move(str(source), str(dest))
    return str(dest)


def apply_folder(item_id: str, folder: str) -> None:
    if not item_id or not folder:
        return
    with queue_lock:
        targets = list(pending)
        if current is not None:
            targets.append(current)
        for item in targets:
            if item.get("id") == item_id:
                set_folder(item, folder)
                return
    saved = load_history()
    for record in saved:
        if record.get("id") != item_id:
            continue
        record["folder"] = folder
        if record.get("path"):
            try:
                record["path"] = place_file(str(record["path"]), folder)
            except OSError:
                pass
        save_history()
        if last_card.get("id") == item_id:
            last_card["folder"] = folder
            last_card["path"] = record.get("path") or last_card.get("path")
        return
    if last_card.get("id") == item_id:
        last_card["folder"] = folder
        if last_card.get("path"):
            try:
                last_card["path"] = place_file(str(last_card["path"]), folder)
            except OSError:
                pass


def rename_item(item_id: str, name: str) -> bool:
    value = name.strip()
    if not item_id or not value:
        return False
    with queue_lock:
        for item in pending:
            if item.get("id") == item_id:
                set_part_name(item, value)
                return True
        if current and current.get("id") == item_id:
            current["rename_to"] = value
            set_part_name(current, value)
            return True
    saved = load_history()
    for record in saved:
        if record.get("id") != item_id or not record.get("path"):
            continue
        try:
            record["path"] = rename_file(str(record["path"]), value)
        except OSError:
            return False
        record["name"] = value
        save_history()
        if last_card.get("id") == item_id:
            last_card["name"] = value
            last_card["path"] = record["path"]
        return True
    if last_card.get("id") == item_id:
        last_card["name"] = value
        return True
    return False


def rename_file(path: str, name: str) -> str:
    source = Path(path)
    if not source.is_file():
        return path
    cleaned = "".join(ch for ch in name if ch not in '<>:"/\\|?*').strip() or source.stem
    dest = source.with_name(f"{cleaned}{source.suffix}")
    number = 2
    while dest.exists() and dest != source:
        dest = source.with_name(f"{cleaned} {number}{source.suffix}")
        number += 1
    if dest != source:
        source.rename(dest)
    return str(dest)


def remember_download(item: dict, job: dict) -> None:
    clip = (job.get("clips") or [{}])[0]
    if clip.get("state") != "done" and job.get("status") != "done":
        return
    path = str(clip.get("path") or "")
    name = item.get("rename_to") or item.get("name") or "Clip"
    if path and item.get("rename_to"):
        try:
            path = rename_file(path, item["rename_to"])
        except OSError:
            pass
    folder = str(item.get("folder") or "")
    if path and folder:
        try:
            path = place_file(path, folder)
        except OSError:
            pass
    load_history()
    assert history is not None
    history.insert(0, {
        "id": item["id"],
        "name": name,
        "title": item.get("title") or name,
        "start": item.get("start") or "",
        "end": item.get("end") or "",
        "folder": item.get("folder") or "",
        "path": path,
    })
    del history[40:]
    save_history()


def queue_labels() -> list[str]:
    with queue_lock:
        labels = [f"Now: {current['label']}"] if current else []
        labels.extend(f"{index}. {item['label']}" for index, item in enumerate(pending, start=1))
    return labels


def launch_console(request_path: Path) -> subprocess.Popen | None:
    command = runtime.clipper_argv("--job", str(request_path))
    popen_kwargs: dict = {
        "cwd": str(ROOT),
        "close_fds": True,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP
        if SHOW_DOWNLOAD_WINDOW and getattr(subprocess, "CREATE_NEW_CONSOLE", 0):
            command.append("--console")
            flags |= subprocess.CREATE_NEW_CONSOLE
        else:
            flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
        popen_kwargs["creationflags"] = flags
    else:
        popen_kwargs["start_new_session"] = True
    if frozen():
        global _download_log
        HOST_DIR.mkdir(parents=True, exist_ok=True)
        _download_log = open(HOST_DIR / "server.log", "a", encoding="utf-8")
        popen_kwargs["stdout"] = _download_log
        popen_kwargs["stderr"] = _download_log
    proc = subprocess.Popen(command, **popen_kwargs)
    global active_download
    active_download = proc
    return proc


def stop_download_process() -> None:
    proc = active_download
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def mark_job_failed(item: dict, message: str) -> None:
    native.write_job(
        {
            "id": item["id"],
            "status": "error",
            "error": message,
            "clips": [{"name": item.get("name") or "Clip", "state": "error", "message": message, "path": ""}],
            "log": [],
            "progress": 0,
            "progress_text": message,
        }
    )


def run_one(item: dict) -> str:
    global active_download
    item["started"] = True
    native.stop_download()
    request_path = HOST_DIR / f"job-{item['id']}.json"
    request_path.write_text(json.dumps({"id": item["id"], "clips": item["payload"]}), encoding="utf-8")
    native.write_job(
        {
            "id": item["id"],
            "status": "running",
            "error": "",
            "clips": [{"name": item["label"], "state": "queued", "message": "Starting download…", "path": ""}],
            "log": [],
            "progress": 0,
            "progress_text": "Starting download…",
        }
    )
    proc = launch_console(request_path)
    if proc is None:
        mark_job_failed(item, "The download didn't start.")
        return "done"
    while True:
        if not pause_gate.is_set():
            stop_download_process()
            active_download = None
            return "paused"
        job = native.read_job() or {}
        if job.get("id") == item["id"] and job.get("status") not in {"", "running"}:
            break
        if proc.poll() is not None:
            break
        time.sleep(0.4)
    active_download = None
    if not pause_gate.is_set():
        return "paused"
    job = native.read_job() or {}
    if job.get("id") != item["id"] or job.get("status") in {"", "running"}:
        mark_job_failed(item, "The download stopped before it finished.")
        job = native.read_job() or {}
    if job.get("id") == item["id"]:
        remember_download(item, job)
        clip = (job.get("clips") or [{}])[0]
        saved_ok = clip.get("state") == "done" or job.get("status") == "done"
        path = str(clip.get("path") or item.get("folder") or "")
        if saved_ok:
            saved_rows = load_history()
            if saved_rows and saved_rows[0].get("id") == item["id"]:
                path = str(saved_rows[0].get("path") or path)
        last_card.clear()
        last_card.update({
            "id": item["id"],
            "name": item.get("rename_to") or item.get("name") or "Clip",
            "title": item.get("title") or "",
            "start": item.get("start") or "",
            "end": item.get("end") or "",
            "folder": item.get("folder") or "",
            "path": path,
            "done": saved_ok,
            "failed": not saved_ok,
        })
    return "done"


def worker() -> None:
    global current, worker_started
    while True:
        pause_gate.wait()
        with queue_lock:
            if held_id:
                pause_gate.clear()
                continue
            if not pending:
                current = None
                worker_started = False
                return
            item = pending.pop(0)
            current = item
            conflict = None if item.get("waiting_name") else name_conflict(str(item.get("folder") or ""), str(item.get("name") or ""), str(item.get("id") or ""))
            if conflict:
                pending.insert(0, item)
                current = None
                halt_for_name(item, conflict)
                continue
        outcome = run_one(item)
        if outcome == "paused":
            with queue_lock:
                if current is item:
                    current = None
                if item not in pending:
                    pending.insert(0, item)
            continue
        with queue_lock:
            if current is item:
                current = None


def accept_save(message: dict) -> dict:
    global worker_started
    clip = message.get("clip")
    clips = message.get("clips")
    if isinstance(clips, list) and clips:
        payload = clips
    elif isinstance(clip, dict):
        payload = [clip]
    else:
        return {"ok": False, "error": "No clip to save."}
    first = payload[0] if isinstance(payload[0], dict) else {}
    missing = server.missing_tools_message()
    if missing:
        return {"ok": False, "error": missing}
    if not str(first.get("url") or "").strip():
        return {"ok": False, "error": "That save is missing the video link."}
    part = (first.get("parts") or [{}])[0] if isinstance(first.get("parts"), list) else first
    if not isinstance(part, dict):
        part = {}
    if not str(part.get("start") or first.get("start") or "").strip() or not str(part.get("end") or first.get("end") or "").strip():
        return {"ok": False, "error": "That save is missing the in or out mark."}
    kind = str(first.get("format") or "mp4").lower()
    if kind not in {"mp4", "mp3"}:
        return {"ok": False, "error": "Clipper saves mp4 and mp3."}
    job_id = uuid.uuid4().hex[:12]
    facts = clip_facts(payload)
    item = {"id": job_id, "label": facts["name"], "payload": payload, "started": False, **facts}
    with queue_lock:
        conflict = name_conflict(facts["folder"], facts["name"])
        pending.append(item)
        place = len(pending) + (1 if current else 0)
        start = not worker_started
        if start:
            worker_started = True
        if conflict:
            reply = halt_for_name(item, conflict)
            reply["queued"] = place
            start_worker = start
        else:
            reply = {"ok": True, "id": job_id, "queued": place}
            start_worker = start
    if start_worker:
        threading.Thread(target=worker, daemon=True).start()
    return reply


def resolved_path(raw: str | Path) -> Path | None:
    text = str(raw or "").strip().strip('"')
    if not text:
        return None
    try:
        return Path(text).expanduser().resolve()
    except OSError:
        return None


def path_key(path: Path) -> str:
    return str(path).casefold()


def known_open_keys() -> set[str]:
    keys: set[str] = set()

    def add(raw: str | Path | None, *, folder: bool = False) -> None:
        if folder:
            target = resolved_path(save_folder(str(raw or "")))
        else:
            target = resolved_path(raw or "")
        if target is None:
            return
        keys.add(path_key(target))
        keys.add(path_key(target.parent))

    add(server.CLIP_DIR, folder=True)
    for item in load_history():
        add(item.get("path"))
        add(item.get("folder"), folder=True)
    with queue_lock:
        rows = [dict(item) for item in pending]
        if current:
            rows.append(dict(current))
    if last_card:
        rows.append(dict(last_card))
    for item in rows:
        add(item.get("path"))
        add(item.get("folder"), folder=True)
    job = native.read_job() or {}
    for clip in job.get("clips") or []:
        if isinstance(clip, dict):
            add(clip.get("path"))
            add(clip.get("folder"), folder=True)
    return keys


def open_place(path: str) -> bool:
    target = resolved_path(path)
    if target is None:
        return False
    keys = known_open_keys()
    clip_root = resolved_path(server.CLIP_DIR)
    allowed = path_key(target) in keys or path_key(target.parent) in keys
    if not allowed and clip_root is not None:
        root_key = path_key(clip_root)
        target_key = path_key(target)
        allowed = target_key == root_key or target_key.startswith(root_key + os.sep)
    if not allowed:
        return False
    if sys.platform == "darwin":
        if target.is_file():
            subprocess.Popen(["open", "-R", str(target)])
            return True
        folder = target if target.is_dir() else target.parent
        if folder.exists():
            subprocess.Popen(["open", str(folder)])
            return True
        return False
    if target.is_file():
        subprocess.Popen(["explorer", f"/select,{target}"])
        return True
    folder = target if target.is_dir() else target.parent
    if folder.exists():
        subprocess.Popen(["explorer", str(folder)])
        return True
    return False


def start_api_token() -> str:
    global API_TOKEN
    API_TOKEN = secrets.token_urlsafe(32)
    path = native.token_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(API_TOKEN + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return API_TOKEN


def allowed_origin(origin: str) -> bool:
    text = str(origin or "").strip()
    if not text:
        return True
    if text in {f"http://127.0.0.1:{ADDRESS[1]}", f"http://localhost:{ADDRESS[1]}"}:
        return True
    return text.startswith("chrome-extension://") or text.startswith("moz-extension://")


def job_status(job_id: str) -> dict:
    job = native.read_job()
    if not job:
        return {"ok": False, "error": "That download is no longer here."}
    if job_id and job.get("id") != job_id:
        return {"ok": False, "error": "That download is no longer here."}
    return {"ok": True, **job}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def add_cors_headers(self) -> None:
        origin = str(self.headers.get("Origin") or "").strip()
        if origin and allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Clipper-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Vary", "Origin")

    def send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.add_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path) -> None:
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", UI_TYPES.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.add_cors_headers()
        if path.suffix == ".html" and API_TOKEN:
            self.send_header(
                "Set-Cookie",
                f"{TOKEN_COOKIE}={API_TOKEN}; Path=/; HttpOnly; SameSite=Strict",
            )
        self.end_headers()
        self.wfile.write(data)

    def read_json(self) -> dict | None:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            message = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return None
        return message if isinstance(message, dict) else None

    def request_token(self) -> str:
        header = str(self.headers.get(TOKEN_HEADER) or "").strip()
        if header:
            return header
        cookie = SimpleCookie()
        try:
            cookie.load(str(self.headers.get("Cookie") or ""))
        except Exception:
            return ""
        morsel = cookie.get(TOKEN_COOKIE)
        return str(morsel.value).strip() if morsel else ""

    def refuse(self, code: int, error: str) -> None:
        self.send_json(code, {"ok": False, "error": error})

    def authorize(self, *, need_json: bool) -> bool:
        if not allowed_origin(self.headers.get("Origin") or ""):
            self.refuse(403, "Clipper refused that request.")
            return False
        if need_json:
            content_type = str(self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self.refuse(415, "Clipper accepts JSON only.")
                return False
        got = self.request_token()
        if not API_TOKEN or not got or not hmac.compare_digest(got, API_TOKEN):
            self.refuse(401, "Clipper refused that request.")
            return False
        return True

    def serve_ui(self, request_path: str) -> bool:
        if not UI_DIST.is_dir():
            return False
        relative = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")
        target = (UI_DIST / relative).resolve()
        try:
            target.relative_to(UI_DIST.resolve())
        except ValueError:
            return False
        if target.is_file():
            self.send_file(target)
            return True
        if request_path in {"", "/"}:
            index = UI_DIST / "index.html"
            if index.is_file():
                self.send_file(index)
                return True
        return False

    def do_OPTIONS(self) -> None:
        if not allowed_origin(self.headers.get("Origin") or ""):
            self.refuse(403, "Clipper refused that request.")
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.add_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path)
        if path.path == "/health":
            if not allowed_origin(self.headers.get("Origin") or ""):
                self.refuse(403, "Clipper refused that request.")
                return
            self.send_json(200, {"ok": True})
            return
        if path.path == "/job":
            if not self.authorize(need_json=False):
                return
            job_id = parse_qs(path.query).get("id", [""])[0]
            reply = job_status(job_id)
            self.send_json(200 if reply.get("ok") else 404, reply)
            return
        if path.path == "/window":
            if not self.authorize(need_json=False):
                return
            self.send_json(200, window_state())
            return
        if self.serve_ui(path.path):
            return
        self.send_json(404, {"ok": False, "error": "Unknown request."})

    def do_POST(self) -> None:
        route = urlparse(self.path).path
        if route not in {
            "/save",
            "/save/name",
            "/save/cancel",
            "/window/rename",
            "/window/pick",
            "/window/open",
            "/window/ytdlp-update",
            "/window/browser",
        }:
            self.send_json(404, {"ok": False, "error": "Unknown request."})
            return
        if not self.authorize(need_json=True):
            return
        if route == "/save":
            message = self.read_json()
            if message is None:
                self.send_json(400, {"ok": False, "error": "Clipper couldn't read that save."})
                return
            try:
                self.send_json(200, accept_save(message))
            except OSError as error:
                self.send_json(500, {"ok": False, "error": str(error)})
            return
        if route == "/save/name":
            message = self.read_json() or {}
            self.send_json(200, apply_save_name(str(message.get("id") or ""), str(message.get("name") or "")))
            return
        if route == "/save/cancel":
            message = self.read_json() or {}
            self.send_json(200, cancel_save_name(str(message.get("id") or "")))
            return
        if route == "/window/rename":
            message = self.read_json() or {}
            ok = rename_item(str(message.get("id") or ""), str(message.get("name") or ""))
            self.send_json(200, {"ok": ok})
            return
        if route == "/window/pick":
            message = self.read_json() or {}
            folder = pick_folder_for(str(message.get("id") or ""), str(message.get("start") or ""))
            self.send_json(200, {"ok": bool(folder), "folder": folder})
            return
        if route == "/window/open":
            message = self.read_json() or {}
            ok = open_place(str(message.get("path") or ""))
            if ok:
                self.send_json(200, {"ok": True})
                return
            self.refuse(403, "Clipper can open only its own clips.")
            return
        if route == "/window/browser":
            message = self.read_json() or {}
            self.send_json(200, browser_setup.choose_browser(str(message.get("browser") or "")))
            return
        self.send_json(200, {"ok": True, "ytdlp": server.start_yt_dlp_update()})


def describe(job: dict | None) -> tuple[str, str]:
    if not job or not job.get("ok"):
        return "Ready", "Save a clip from YouTube."
    clip = (job.get("clips") or [{}])[0]
    state = str(clip.get("state") or "")
    status = str(job.get("status") or "")
    if status == "running" or state in {"queued", "downloading", "saving"}:
        detail = clip.get("message") or job.get("progress_text") or "Starting download…"
        return "Saving…", str(detail)
    if state == "done" or status == "done":
        detail = str(clip.get("message") or "Saved.")
        path = str(clip.get("path") or "")
        return "Saved", f"{detail}\n{path}".strip()
    detail = clip.get("message") or job.get("error") or "The clip wasn't saved."
    return "Not saved", str(detail)


def shown_clip(job: dict) -> dict | None:
    with queue_lock:
        active = dict(current) if current else None
        waiting = None
        if held_id and active is None:
            for item in pending:
                if item.get("id") == held_id:
                    waiting = dict(item)
                    break
    if waiting:
        waiting["path"] = waiting.get("folder") or ""
        waiting["busy"] = True
        return waiting
    if active:
        path = ""
        if job.get("ok") and job.get("id") == active.get("id"):
            path = str((job.get("clips") or [{}])[0].get("path") or "")
        active["path"] = path or active.get("folder") or ""
        active["busy"] = True
        return active
    if last_card:
        held = dict(last_card)
        held["busy"] = False
        return held
    saved = load_history()
    if saved:
        latest = dict(saved[0])
        latest["path"] = latest.get("path") or latest.get("folder") or ""
        latest["busy"] = False
        latest["done"] = True
        return latest
    return None


def queue_rows() -> list[dict]:
    with queue_lock:
        rows = []
        if current:
            rows.append(dict(current))
        rows.extend(dict(item) for item in pending)
    for row in rows:
        row["path"] = row.get("folder") or ""
    return rows


def window_state() -> dict:
    job = job_status("")
    clip = shown_clip(job if job.get("ok") else {})
    state_title, _body = describe(job if job.get("ok") else None)
    if clip:
        if clip.get("waiting_name"):
            state_title = "Waiting for a new name"
        elif clip.get("busy") and not (
            job.get("ok")
            and job.get("id") == clip.get("id")
            and (job.get("status") == "done" or str((job.get("clips") or [{}])[0].get("state") or "") == "done")
        ):
            state_title = "Saving…"
        elif clip.get("failed"):
            state_title = "Not saved"
        elif clip.get("done"):
            state_title = "Saved"
    else:
        state_title = "Ready"
    clip_id = str((clip or {}).get("id") or "")
    now = time.time()
    if clip_id != _phase["id"]:
        _phase["id"] = clip_id
        _phase["since"] = now
    percent, activity = stage_progress(job, clip, now - _phase["since"])
    public_clip = None
    if clip:
        public_clip = {
            key: clip.get(key)
            for key in ("id", "name", "title", "start", "end", "folder", "path", "busy", "done", "failed")
        }
    return {
        "ok": True,
        "status": state_title,
        "clip": public_clip,
        "queue": [
            {key: row.get(key) for key in ("id", "name", "title", "start", "end", "folder", "path")}
            for row in queue_rows()
        ],
        "history": load_history(),
        "progress": percent,
        "activity": activity,
        "log": [str(line) for line in (job.get("log") or [])] if job.get("ok") else [],
        "ytdlp": server.ytdlp_status(),
        "tools": server.tool_status(),
        "tools_error": server.missing_tools_message(),
        "browser": browser_setup.browser_state(),
    }


def folder_start(start: str) -> Path:
    initial = Path(start) if start else ROOT / "clips"
    if initial.is_file() or not initial.exists():
        initial = initial.parent if initial.parent.exists() else ROOT / "clips"
    return initial


def pick_folder_for(item_id: str, start: str) -> str:
    if not item_id:
        return ""
    if not _pick_lock.acquire(blocking=False):
        return ""
    try:
        initial = str(folder_start(start))
        chosen = ""
        if ui_window is not None:
            try:
                import webview

                result = ui_window.create_file_dialog(webview.FOLDER_DIALOG, directory=initial)
            except Exception:
                result = None
            chosen = result[0] if result else ""
        if chosen:
            apply_folder(item_id, chosen)
        return chosen
    finally:
        _pick_lock.release()


def stage_progress(job: dict, clip: dict | None, elapsed: float) -> tuple[float, str]:
    """A rough bar: a little while it prepares, most of the bar while bytes move, then the end."""
    if not clip:
        return 0.0, ""
    same = bool(job.get("ok") and job.get("id") == clip.get("id"))
    piece = (job.get("clips") or [{}])[0] if same else {}
    state = str(piece.get("state") or "")
    message = str(piece.get("message") or "")
    text = str(job.get("progress_text") or "") if same else ""
    real = float(job.get("progress") or 0) if same else 0.0
    words = text or message
    finished = (bool(clip.get("done")) and not clip.get("busy")) or (same and (state == "done" or job.get("status") == "done"))
    if finished and not clip.get("failed"):
        return 100.0, "Saved"
    if clip.get("failed") and not clip.get("busy"):
        return 0.0, (message if same else "") or "Not saved"
    if not clip.get("busy"):
        return 0.0, ""
    lowered = words.lower()
    if state == "saving" or "saving the clip" in lowered or "moving the clip" in lowered or "merging" in lowered:
        return min(99.0, 90.0 + min(real, 100.0) * 0.09), words or "Saving the clip"
    if real > 0:
        return 20.0 + min(real, 100.0) * 0.70, words or "Downloading"
    if "downloading the clip" in lowered or "downloading the marked" in lowered:
        return 20.0, words or "Downloading"
    return min(20.0, 2.0 + elapsed * 1.6), words or "Starting download…"


class WindowApi:
    def pick_folder(self, item_id: str, start: str = "") -> str:
        return pick_folder_for(str(item_id or ""), str(start or ""))

    def open_path(self, path: str) -> None:
        open_place(str(path or ""))

    def rename(self, item_id: str, name: str) -> bool:
        return rename_item(str(item_id or ""), str(name or ""))

    def update_ytdlp(self) -> dict:
        return server.start_yt_dlp_update()

    def choose_browser(self, browser: str) -> dict:
        return browser_setup.choose_browser(str(browser or ""))


def run_webview(server: ThreadingHTTPServer) -> bool:
    global ui_window
    index = UI_DIST / "index.html"
    if not index.is_file():
        return False
    try:
        import webview
    except ImportError:
        return False
    api = WindowApi()
    ui_window = webview.create_window(
        "Clipper",
        f"http://{ADDRESS[0]}:{ADDRESS[1]}/",
        js_api=api,
        width=1120,
        height=740,
        min_size=(960, 640),
        background_color="#0c1117",
        text_select=True,
    )

    def close() -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    ui_window.events.closed += close
    icon = window_icon()
    webview.start(icon=str(icon) if icon is not None else None)
    ui_window = None
    return True


def window_icon() -> Path | None:
    candidates = [ROOT / "clipper.ico"]
    if sys.platform == "darwin":
        candidates = [
            ROOT / "ui" / "public" / "clipper-icon.png",
            ROOT / "assets" / "clipper-scissors.png",
            ROOT / "clipper.ico",
        ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def run_window(server: ThreadingHTTPServer) -> None:
    if run_webview(server):
        return
    raise SystemExit(
        "Clipper could not open its window. Build the window in ui, install pywebview, and start Clipper again."
    )


def running() -> bool:
    try:
        with urlopen(f"http://{ADDRESS[0]}:{ADDRESS[1]}/health", timeout=0.5) as response:
            return response.status == 200
    except OSError:
        return False


def main() -> None:
    if running():
        print("Clipper is already running.")
        return
    try:
        ensure_history_file()
    except OSError as error:
        raise SystemExit(f"Clipper could not create {HISTORY_FILE}: {error}") from error
    start_api_token()
    httpd = ThreadingHTTPServer(ADDRESS, Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(target=server.check_yt_dlp_update, daemon=True).start()
    run_window(httpd)


def run_pick_folder() -> None:
    initial = sys.argv[2] if len(sys.argv) > 2 else ""
    dest = Path(sys.argv[3]) if len(sys.argv) > 3 else HOST_DIR / "browse-result.txt"
    spec = importlib.util.spec_from_file_location("clipper_pick_folder", runtime.resource("host", "pick_folder.py"))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    dest.write_text(module.pick(initial), encoding="utf-8")


if __name__ == "__main__":
    if "--job" in sys.argv:
        server.main()
    elif len(sys.argv) > 1 and sys.argv[1] == "--pick-folder":
        run_pick_folder()
    else:
        main()
