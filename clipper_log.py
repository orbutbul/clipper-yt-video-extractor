"""Append-only timestamped log for Clipper (server, helper, extension)."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_FILE = ROOT / "host" / "clipper.log"
_lock = threading.Lock()


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def write(source: str, message: str, job_id: str = "") -> None:
    text = str(message or "").replace("\r", "").strip()
    if not text:
        return
    job = f" [{job_id}]" if job_id else ""
    line = f"{stamp()} [{source}]{job} {text}\n"
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            with LOG_FILE.open("a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
