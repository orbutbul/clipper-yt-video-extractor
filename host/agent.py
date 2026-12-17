"""Clipper on this computer. Firefox only sends the clip; this program downloads it."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
HOST_DIR = Path(__file__).resolve().parent
ADDRESS = ("127.0.0.1", 8734)

spec = importlib.util.spec_from_file_location("clipper_native_host", HOST_DIR / "host.py")
native = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(native)


def launch_console(request_path: Path) -> None:
    exe = Path(sys.executable)
    python = exe if exe.name.lower() != "pythonw.exe" else exe.with_name("python.exe")
    flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [str(python if python.exists() else exe), "-u", str(ROOT / "server.py"), "--job", str(request_path), "--console"],
        cwd=str(ROOT),
        creationflags=flags,
        close_fds=True,
    )


def accept_save(message: dict) -> dict:
    clip = message.get("clip")
    clips = message.get("clips")
    if isinstance(clips, list) and clips:
        payload = clips
    elif isinstance(clip, dict):
        payload = [clip]
    else:
        return {"ok": False, "error": "No clip to save."}
    native.stop_download()
    job_id = uuid.uuid4().hex[:12]
    request_path = HOST_DIR / f"job-{job_id}.json"
    request_path.write_text(json.dumps({"id": job_id, "clips": payload}), encoding="utf-8")
    native.write_job(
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
    launch_console(request_path)
    return {"ok": True, "id": job_id}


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

    def send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path)
        if path.path == "/health":
            self.send_json(200, {"ok": True})
            return
        if path.path == "/job":
            job_id = parse_qs(path.query).get("id", [""])[0]
            reply = job_status(job_id)
            self.send_json(200 if reply.get("ok") else 404, reply)
            return
        self.send_json(404, {"ok": False, "error": "Unknown request."})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/save":
            self.send_json(404, {"ok": False, "error": "Unknown request."})
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            message = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self.send_json(400, {"ok": False, "error": "Clipper couldn't read that save."})
            return
        if not isinstance(message, dict):
            self.send_json(400, {"ok": False, "error": "Clipper couldn't read that save."})
            return
        try:
            self.send_json(200, accept_save(message))
        except OSError as error:
            self.send_json(500, {"ok": False, "error": str(error)})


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


def run_window(server: ThreadingHTTPServer) -> None:
    import tkinter as tk

    root = tk.Tk()
    root.title("Clipper")
    root.geometry("420x160")
    root.configure(bg="#16130f")
    root.resizable(False, False)
    status = tk.Label(root, text="Ready", bg="#16130f", fg="#efd7a8", font=("Segoe UI", 18))
    status.pack(anchor="w", padx=16, pady=(16, 4))
    detail = tk.Label(
        root,
        text="Save a clip from YouTube.",
        bg="#16130f",
        fg="#f6f1e7",
        font=("Segoe UI", 11),
        justify="left",
        wraplength=388,
    )
    detail.pack(anchor="w", padx=16)
    shown = {"title": ""}

    def refresh() -> None:
        title, body = describe(job_status(""))
        status.configure(text=title)
        detail.configure(text=body)
        if title == "Saving…" and shown["title"] != "Saving…":
            root.deiconify()
            root.lift()
        shown["title"] = title
        root.after(500, refresh)

    def close() -> None:
        root.destroy()
        threading.Thread(target=server.shutdown, daemon=True).start()

    root.protocol("WM_DELETE_WINDOW", close)
    refresh()
    root.mainloop()


def running() -> bool:
    try:
        with urlopen(f"http://{ADDRESS[0]}:{ADDRESS[1]}/health", timeout=0.5) as response:
            return response.status == 200
    except OSError:
        return False


def main() -> None:
    if running():
        return
    server = ThreadingHTTPServer(ADDRESS, Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    run_window(server)


if __name__ == "__main__":
    main()
