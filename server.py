"""Local page for saving YouTube clips with yt-dlp."""

from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from queue import Empty, Queue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import clipper_log

HOST = "127.0.0.1"
PORT = 8765
ROOT = Path(__file__).resolve().parent
DOWNLOADS = Path.home() / "Downloads"
PRESETS = {
    "mp4": DOWNLOADS / "Clips",
}
KNOWN_FORMATS = frozenset({"mp4"})
VIDEO_FORMATS = {
    "best": "bv*[vcodec^=avc1]+ba[ext=m4a]/bv*+ba/b",
    "1080": "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba[ext=m4a]/b",
    "720": "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720]+ba[ext=m4a]/b",
    "480": "bv*[height<=480][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=480]+ba[ext=m4a]/b",
}


def default_quality(kind: str) -> str:
    return "1080"


def quality_allowed(kind: str, quality: str) -> bool:
    return kind == "mp4" and quality in VIDEO_FORMATS


DOWNLOAD_MODES = frozenset({"auto", "native", "hls"})
LONG_VIDEO_S = 10 * 60
HLS_CLIP_MAX_S = 45.0
HLS_CLIP_RATIO = 0.08
PLAYER_FALLBACK = ["--extractor-args", "youtube:player_client=tv,android_vr,web"]
MAX_CLIPS = 40
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HIDDEN_BIN = ROOT / "hidden-bin"
PID_FILE = ROOT / "host" / "server.pid"
YT_DLP = [sys.executable, "-u", "-m", "yt_dlp"]
YT_DLP_FLAGS = [
    "--no-update",
    "--js-runtimes",
    "node",
    "--no-playlist",
    "--retries",
    "3",
    "--fragment-retries",
    "3",
    "--extractor-retries",
    "2",
    "--socket-timeout",
    "20",
    "--concurrent-fragments",
    "4",
    "--sleep-requests",
    "0",
    "--newline",
    "--downloader-args",
    "ffmpeg:-nostdin -stats",
]


def yt_dlp_command(*extra: str) -> list[str]:
    args = [*YT_DLP, *YT_DLP_FLAGS, *extra]
    browser = os.environ.get("CLIPPER_COOKIES_FROM_BROWSER", "").strip()
    if browser:
        args[len(YT_DLP) : len(YT_DLP)] = ["--cookies-from-browser", browser]
    return args


def download_window(clips: list[dict]) -> tuple[float, float | None] | None:
    starts = [float(clip["start"]) for clip in clips if clip.get("start") is not None]
    ends = [float(clip["end"]) for clip in clips if clip.get("end") is not None]
    if not starts and not ends:
        return None
    begin = max(0.0, (min(starts) if starts else 0.0) - 2.0)
    finish = (max(ends) + 2.0) if ends else None
    if finish is not None and finish <= begin:
        finish = begin + 1.0
    return begin, finish


def download_range(clips: list[dict]) -> list[str]:
    window = download_window(clips)
    if window is None:
        return []
    begin, finish = window
    span = f"*{begin:.3f}-inf" if finish is None else f"*{begin:.3f}-{finish:.3f}"
    return ["--download-sections", span]


def parse_download_mode(raw) -> str:
    mode = str(raw or "auto").strip().lower()
    aliases = {
        "full": "native",
        "native_full": "native",
        "always": "native",
        "hls_sections": "hls",
        "hls-clip": "hls",
    }
    mode = aliases.get(mode, mode)
    if mode not in DOWNLOAD_MODES:
        raise ValueError("Download mode must be auto, native, or hls.")
    return mode


def window_length(window: tuple[float, float | None] | None) -> float | None:
    if window is None:
        return None
    begin, finish = window
    if finish is None:
        return None
    return max(0.0, finish - begin)


def choose_download_method(
    mode: str, window: tuple[float, float | None] | None, duration: float | None
) -> str:
    if mode == "native":
        return "native"
    want_hls = mode == "hls"
    if mode == "auto":
        span = window_length(window)
        want_hls = (
            window is not None
            and duration is not None
            and duration > LONG_VIDEO_S
            and span is not None
            and 0 < span <= HLS_CLIP_MAX_S
            and span / duration <= HLS_CLIP_RATIO
        )
    if want_hls and window is not None:
        return "hls"
    return "native"


def download_arg_sets(quality: str, method: str, clips: list[dict] | None) -> list[list[str]]:
    fmt = ["-f", VIDEO_FORMATS[quality], "--merge-output-format", "mp4"]
    hls = ["-S", "proto:m3u8", *download_range(clips or [])]
    if method == "hls":
        return [fmt + hls, fmt + hls + PLAYER_FALLBACK, fmt, fmt + PLAYER_FALLBACK]
    return [fmt, fmt + PLAYER_FALLBACK]


def probe_url_seconds(url: str) -> float | None:
    try:
        result = subprocess.run(
            yt_dlp_command("--print", "%(duration)s", "--skip-download", url),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=40,
            **hidden_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (result.stdout or "").strip().splitlines()
    if not text:
        return None
    try:
        return float(text[-1])
    except ValueError:
        return None


def section_origin(window: tuple[float, float | None] | None, file_len: float | None) -> float:
    if window is None or file_len is None:
        return 0.0
    begin, finish = window
    if finish is not None and file_len > (finish - begin) + 5:
        return 0.0
    return begin


def log_has_403(job: dict) -> bool:
    return any("403" in line or "Forbidden" in line for line in (job.get("log") or [])[-40:])


def clear_ytdlp_cache() -> None:
    subprocess.run(
        [*YT_DLP, "--rm-cache-dir"],
        capture_output=True,
        **hidden_kwargs(),
    )

lock = threading.Lock()
browse_lock = threading.Lock()
download_gate = threading.Lock()
jobs: dict[str, dict] = {}
busy = False
current_job_id: str | None = None
active_process: subprocess.Popen | None = None
produced: set[str] = set()


def tool_status() -> dict:
    return {
        "yt_dlp": shutil.which("yt-dlp") is not None,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
    }


def parse_time(value: str) -> float | None:
    text = "".join(str(value or "").split())
    if not text:
        return None
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}(?:\.\d+)?", text):
        raise ValueError(f"Couldn't read the time \"{value}\". Use 1:20, or +15 for a length.")
    parts = [float(part) for part in text.split(":")]
    if any(part >= 60 for part in parts[1:]):
        raise ValueError(f"Couldn't read the time \"{value}\". Seconds and minutes stay under 60.")
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def resolve_span(start_raw: str, end_raw: str, label: str) -> tuple[float | None, float | None]:
    start_text = "".join(str(start_raw or "").split())
    if start_text.startswith("+"):
        raise ValueError(f"{label}: put +15 in the end box. That counts seconds after the start.")
    try:
        start = parse_time(start_text)
    except ValueError as error:
        raise ValueError(f"{label}: {error}") from error
    end_text = "".join(str(end_raw or "").split())
    if end_text.startswith("+"):
        try:
            length = parse_time(end_text[1:])
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from error
        if length is None or length <= 0:
            raise ValueError(f"{label}: use +15 or +1:30 for a length after the start.")
        end = (start or 0) + length
    else:
        try:
            end = parse_time(end_text)
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from error
    if start is not None and end is not None and end <= start:
        raise ValueError(f"{label} ends at or before it starts.")
    return start, end


DOWNLOAD_PERCENT = re.compile(r"\[download\]\s+(\d+(?:\.\d+)?)%")
FFMPEG_TIME = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
FFMPEG_OUT_MS = re.compile(r"out_time_ms=(\d+)")
FFMPEG_OUT_US = re.compile(r"out_time_us=(\d+)")
NAME_CONFLICTS = frozenset({"ask", "stop"})


def parse_download_percent(text: str) -> float | None:
    match = DOWNLOAD_PERCENT.search(text or "")
    if not match:
        return None
    return float(match.group(1))


def parse_ffmpeg_seconds(text: str) -> float | None:
    match = FFMPEG_OUT_US.search(text or "")
    if match:
        return int(match.group(1)) / 1_000_000
    match = FFMPEG_OUT_MS.search(text or "")
    if match:
        value = int(match.group(1))
        return value / 1_000_000 if value > 10_000_000 else value / 1000
    match = FFMPEG_TIME.search(text or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_padding(raw: dict) -> tuple[float, float]:
    def read(key: str) -> float:
        value = raw.get(key)
        if value in (None, ""):
            return 0.0
        try:
            seconds = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError("Padding has to be a number of seconds.") from error
        if seconds < 0:
            raise ValueError("Padding can't be negative.")
        if seconds > 60:
            raise ValueError("Padding stays under 60 seconds.")
        return seconds

    return read("pad_before"), read("pad_after")


def apply_padding(start: float | None, end: float | None, pad_before: float, pad_after: float) -> tuple[float | None, float | None]:
    new_start = start if start is None else max(0.0, start - pad_before)
    new_end = end if end is None else end + pad_after
    return new_start, new_end


def clamp_span(start: float | None, end: float | None, duration: float) -> tuple[float | None, float | None]:
    if start is not None:
        start = min(max(0.0, start), max(0.0, duration))
    if end is not None:
        end = min(max(0.0, end), duration)
    return start, end


def destination_for(folder: Path, name: str, ext: str) -> Path:
    return Path(folder) / safe_name(name or "clip", ext)


def check_span(start: float | None, end: float | None, duration: float, label: str) -> None:
    if duration <= 0:
        raise ValueError(f"{label}: couldn't read how long that video is.")
    if start is not None and start < 0:
        raise ValueError(f"{label}: the start is before 0:00.")
    if start is not None and start >= duration:
        raise ValueError(f"{label}: the in point is past the end of the video.")
    if end is not None and end > duration + 0.05:
        raise ValueError(f"{label}: the out point is past the end of the video.")
    if start is not None and end is not None and end <= start:
        raise ValueError(f"{label} ends at or before it starts.")


def safe_name(name: str, ext: str) -> str:
    cleaned = "".join(ch for ch in name if ch not in '<>:"/\\|?*' and ord(ch) >= 32).strip().rstrip(". ")
    if not cleaned:
        cleaned = "clip"
    suffix = f".{ext}"
    if cleaned.lower().endswith(suffix):
        return cleaned
    return cleaned + suffix


def resolve_folder(raw: str) -> Path:
    text = str(raw or "").strip().strip('"')
    if not text:
        raise ValueError("Choose a folder to save into.")
    path = Path(text)
    if not path.is_absolute():
        path = DOWNLOADS / path
    path = path.resolve()
    if path == Path(path.anchor):
        raise ValueError("Pick a folder inside a drive, not the drive itself.")
    path.mkdir(parents=True, exist_ok=True)
    return path


def clean_entry(raw: dict, index: int) -> list[dict]:
    label = f"Clip {index + 1}"
    if not isinstance(raw, dict):
        raise ValueError(f"{label} is missing its settings.")
    url = str(raw.get("url") or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{label} needs a full link, starting with https://")
    kind = str(raw.get("format") or "mp4").lower()
    if kind not in KNOWN_FORMATS:
        raise ValueError(f"{label} must be mp4 (yt-dlp's merged video file).")
    quality = str(raw.get("quality") or default_quality(kind))
    if not quality_allowed(kind, quality):
        raise ValueError(f"{label} has a quality this page doesn't know.")
    folder = resolve_folder(str(raw.get("folder") or PRESETS[kind]))
    policy = str(raw.get("name_conflict") or "ask").lower()
    if policy not in NAME_CONFLICTS:
        raise ValueError(f"{label}: name conflict must be ask or stop.")
    try:
        download_mode = parse_download_mode(raw.get("download_mode"))
    except ValueError as error:
        raise ValueError(f"{label}: {error}") from error
    pad_before, pad_after = parse_padding(raw)
    parts = raw.get("parts")
    if not isinstance(parts, list):
        parts = [{"name": raw.get("name") or "", "start": raw.get("start") or "", "end": raw.get("end") or ""}]
    if not parts:
        raise ValueError(f"{label} needs at least one part.")
    clips = []
    for part_index, part in enumerate(parts):
        if not isinstance(part, dict):
            raise ValueError(f"{label} has a part this page didn't understand.")
        part_label = label if len(parts) == 1 else f"{label}, part {part_index + 1}"
        mark_start, mark_end = resolve_span(str(part.get("start") or ""), str(part.get("end") or ""), part_label)
        start, end = apply_padding(mark_start, mark_end, pad_before, pad_after)
        clips.append({
            "url": url,
            "format": kind,
            "quality": quality,
            "start": start,
            "end": end,
            "mark_start": mark_start,
            "mark_end": mark_end,
            "folder": folder,
            "name": str(part.get("name") or "").strip(),
            "name_conflict": policy,
            "download_mode": download_mode,
            "pad_before": pad_before,
            "pad_after": pad_after,
            "state": "queued",
            "message": "Waiting",
            "path": "",
        })
    return clips


def open_dialog(initial: str) -> str:
    import tkinter as tk
    from tkinter import filedialog

    start = Path(initial.strip().strip('"')) if initial.strip() else DOWNLOADS
    if start.is_file() or not start.exists():
        start = start.parent if start.parent.exists() else DOWNLOADS
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        chosen = filedialog.askdirectory(
            parent=root,
            initialdir=str(start),
            title="Choose a folder",
            mustexist=False,
        )
    finally:
        root.destroy()
    return chosen or ""


def public_job(job: dict) -> dict:
    return {
        "id": job["id"],
        "status": job["status"],
        "error": job["error"],
        "clips": [
            {
                "name": clip["name"] or "Untitled",
                "state": clip["state"],
                "message": clip["message"],
                "path": clip["path"],
            }
            for clip in job["clips"]
        ],
        "log": job["log"][-80:],
        "progress": job.get("progress"),
        "progress_text": job.get("progress_text") or "",
    }


def remember(job: dict, text: str) -> None:
    with lock:
        job["log"].append(text)
        if len(job["log"]) > 200:
            del job["log"][:-200]
        percent = parse_download_percent(text)
        if percent is not None:
            job["progress"] = percent
            job["progress_text"] = f"Downloading {percent:.0f}%"
        else:
            cut = job.get("cut_duration")
            elapsed = parse_ffmpeg_seconds(text)
            if cut and elapsed is not None and cut > 0:
                job["progress"] = min(100.0, max(0.0, elapsed / cut * 100.0))
                job["progress_text"] = "Saving the clip"
            elif job.get("progress") is None:
                job["progress"] = 0
            if not job.get("progress"):
                lowered = text.lower()
                if "[download] destination:" in lowered or "downloading item" in lowered:
                    job["progress_text"] = "Downloading the clip"
                elif "[youtube]" in lowered or "extracting" in lowered:
                    job["progress_text"] = "Finding the video…"
                elif "[merger]" in lowered:
                    job["progress_text"] = "Merging video and audio"
    noisy = text.startswith("frame=") or "out_time" in text
    if not noisy:
        clipper_log.write("yt-dlp", text, job.get("id") or "")


def mark(job: dict, index: int, state: str, message: str, path: str = "") -> None:
    with lock:
        clip = job["clips"][index]
        clip["state"] = state
        clip["message"] = message
        if path:
            clip["path"] = path


def real_node_dir() -> Path | None:
    hidden = HIDDEN_BIN.resolve()
    suffix = "node.exe" if os.name == "nt" else "node"
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder:
            continue
        path = Path(folder)
        try:
            if path.resolve() == hidden:
                continue
        except OSError:
            continue
        if (path / suffix).is_file():
            return path
    return None


def hidden_env() -> dict[str, str]:
    env = os.environ.copy()
    parts = []
    node_dir = real_node_dir()
    if node_dir:
        parts.append(str(node_dir))
    parts.append(str(HIDDEN_BIN))
    env["PATH"] = os.pathsep.join(parts) + os.pathsep + env.get("PATH", "")
    env["PYTHONUNBUFFERED"] = "1"
    return env


def hidden_kwargs() -> dict:
    info = None
    if os.name == "nt":
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0
    return {
        "creationflags": NO_WINDOW,
        "startupinfo": info,
        "env": hidden_env(),
        "stdin": subprocess.DEVNULL,
    }


def listed_processes() -> list[dict]:
    if os.name != "nt":
        return []
    script = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -match '^(ffmpeg|python|pythonw)\\.exe$' } | "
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
    rows = []
    for item in data:
        try:
            rows.append(
                {
                    "pid": int(item.get("ProcessId") or 0),
                    "name": str(item.get("Name") or ""),
                    "cmd": str(item.get("CommandLine") or ""),
                }
            )
        except (TypeError, ValueError):
            continue
    return rows


def kill_stray_downloads() -> None:
    marker = str(ROOT).lower()
    keep = {os.getpid()}
    with lock:
        if active_process is not None and active_process.pid:
            keep.add(active_process.pid)
    for proc in listed_processes():
        pid = proc["pid"]
        cmd = proc["cmd"]
        low = cmd.lower()
        if pid in keep or pid <= 0 or not cmd:
            continue
        if "server.py" in low and marker in low:
            continue
        if marker in low and ("yt_dlp" in low or "yt-dlp" in low or "ffmpeg" in low or "\\_work\\" in low):
            clipper_log.write("queue", f"kill stray pid={pid} {proc['name']} {cmd[:180]}")
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
        elif "yt_dlp" in low and "download\\clipper" in low.replace("/", "\\"):
            clipper_log.write("queue", f"other clipper still downloading pid={pid}")


def kill_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
        else:
            process.kill()
    except OSError:
        pass
    try:
        process.wait(timeout=5)
    except Exception:
        pass


def job_is_current(job: dict) -> bool:
    with lock:
        if job["status"] != "running":
            return False
        return current_job_id in (None, job["id"])


def abandon_job(job: dict, reason: str) -> None:
    with lock:
        if job["status"] == "running":
            job["status"] = "error"
            job["error"] = reason
            job["progress_text"] = reason
            for clip in job["clips"]:
                if clip["state"] in {"queued", "downloading", "saving"}:
                    clip["state"] = "error"
                    clip["message"] = reason


def stop_active_process() -> None:
    global active_process
    with lock:
        process = active_process
        active_process = None
    kill_process(process)


def terminate_server() -> None:
    global busy, current_job_id
    clipper_log.write("server", "terminate requested")
    stop_active_process()
    with lock:
        busy = False
        current_job_id = None
        for job in jobs.values():
            if job["status"] == "running":
                job["status"] = "error"
                job["error"] = "Server stopped."
                job["progress_text"] = "Server stopped."
                for clip in job["clips"]:
                    if clip["state"] in {"queued", "downloading", "saving"}:
                        clip["state"] = "error"
                        clip["message"] = "Server stopped."
    def die() -> None:
        time.sleep(0.05)
        os._exit(0)

    threading.Thread(target=die, daemon=True).start()


def run_command(args: list[str], job: dict, idle_limit: float = 90.0) -> int:
    global active_process
    started = time.perf_counter()
    job_id = job.get("id") or ""
    shown = " ".join(str(part) for part in args)
    if len(shown) > 500:
        shown = shown[:500] + "…"
    clipper_log.write("cmd", f"start {shown}", job_id)
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        **hidden_kwargs(),
    )
    with lock:
        active_process = process
    assert process.stdout is not None
    lines: Queue[str | None] = Queue()

    def read_stdout() -> None:
        try:
            for line in process.stdout:
                lines.put(line)
        finally:
            lines.put(None)

    threading.Thread(target=read_stdout, daemon=True).start()
    last_output = time.monotonic()
    try:
        while True:
            try:
                line = lines.get(timeout=1)
            except Empty:
                if not job_is_current(job):
                    clipper_log.write("queue", "stop: job replaced", job_id)
                    kill_process(process)
                    return 1
                if time.monotonic() - last_output > idle_limit:
                    clipper_log.write("queue", f"stop: no output for {idle_limit:.0f}s", job_id)
                    kill_process(process)
                    return 1
                continue
            if line is None:
                break
            last_output = time.monotonic()
            cleaned = line.strip()
            if cleaned:
                remember(job, cleaned)
        code = process.wait()
        clipper_log.write(
            "cmd",
            f"exit {code} after {time.perf_counter() - started:.2f}s pid={process.pid}",
            job_id,
        )
        return code
    finally:
        with lock:
            if active_process is process:
                active_process = None


titles: dict[str, str] = {}


def video_title(url: str) -> str:
    if url in titles:
        return titles[url]
    result = subprocess.run(
        [
            *yt_dlp_command("--print", "%(title)s", url),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_kwargs(),
    )
    title = (result.stdout or "").strip().splitlines()
    if result.returncode != 0 or not title:
        raise RuntimeError((result.stderr or result.stdout or "Couldn't read the video title.").strip())
    titles[url] = title[-1].strip()
    return titles[url]


def download_source(url: str, kind: str, quality: str, work: Path, job: dict, clips: list[dict] | None = None) -> Path:
    target = work / ("source.%(ext)s")
    group = clips or []
    window = download_window(group)
    mode = parse_download_mode((group[0].get("download_mode") if group else None) or "auto")
    duration = None
    if mode in {"auto", "hls"} and window is not None:
        duration = probe_url_seconds(url)
        clipper_log.write("download", f"url duration={duration}", job.get("id") or "")
    method = choose_download_method(mode, window, duration)
    clipper_log.write(
        "download",
        f"url={url} quality={quality} mode={mode} method={method} window={window}",
        job.get("id") or "",
    )
    if method == "hls":
        remember(job, "Downloading the marked span (HLS)…")
    attempts = download_arg_sets(quality, method, group)
    last_detail = ""
    with download_gate:
        kill_stray_downloads()
        for index, extra in enumerate(attempts):
            clipper_log.write("download", f"attempt {index + 1}/{len(attempts)}", job.get("id") or "")
            if index:
                if method == "hls" and index == 2:
                    remember(job, "HLS clip download failed. Downloading the full video…")
                else:
                    remember(job, "YouTube blocked that stream. Trying another way…")
                time.sleep(1.5)
                clear_ytdlp_cache()
                kill_stray_downloads()
                for leftover in work.iterdir():
                    if leftover.is_file():
                        leftover.unlink(missing_ok=True)
            args = yt_dlp_command(*extra, "-o", str(target), url)
            code = run_command(args, job)
            if code == 0:
                break
            last_detail = next(
                (line for line in reversed(job.get("log") or []) if line and not line.startswith("[download]")),
                "",
            )
            hls_retry = method == "hls" and index < 2
            if not hls_retry and not log_has_403(job):
                break
        else:
            code = 1
    if code != 0:
        if log_has_403(job):
            raise RuntimeError(
                "YouTube refused the file (HTTP 403). Update yt-dlp, then Refresh the server in Settings and try again."
            )
        raise RuntimeError(last_detail or "yt-dlp stopped before the download finished.")
    files = [path for path in work.iterdir() if path.is_file() and not path.name.endswith(".part")]
    chosen = [path for path in files if path.suffix.lower() == ".mp4"]
    pool = chosen or files
    if not pool:
        raise RuntimeError("yt-dlp finished without creating a file.")
    return max(pool, key=lambda path: path.stat().st_size)


def export_clip(source: Path, clip: dict, job: dict) -> Path:
    ext = clip["format"]
    title = clip["name"] or video_title(clip["url"])
    clip["name"] = title
    folder = Path(clip["folder"])
    destination = destination_for(folder, title, ext)
    used = job.setdefault("used_paths", set())
    taken = str(destination).lower() in used or destination.exists()
    if taken and clip.get("name_conflict") != "number":
        raise ValueError(f"{title}: a file with that name is already in the folder.")
    stem, suffix = destination.stem, destination.suffix
    number = 2
    while str(destination).lower() in used or destination.exists():
        destination = folder / f"{stem} {number}{suffix}"
        number += 1
    used.add(str(destination).lower())
    start = clip["start"]
    end = clip["end"]
    whole = start is None and end is None
    clipper_log.write(
        "ffmpeg",
        f"cut start={start} end={end} source={source.name} dest={destination.name}",
        job.get("id") or "",
    )
    if ext == "mp4" and whole:
        shutil.copy2(source, destination)
        return destination

    span = None if end is None else end - (start or 0)
    if span and span > 0:
        job["cut_duration"] = span
    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats", "-progress", "pipe:1"]
    if start:
        preroll = min(3.0, start)
        args += ["-ss", f"{start - preroll:.3f}"]
        seek_after = preroll
    else:
        seek_after = 0.0
    args += ["-i", str(source)]
    if seek_after:
        args += ["-ss", f"{seek_after:.3f}"]
    if end is not None:
        span = end - (start or 0)
        args += ["-t", f"{span:.3f}"]
    args += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
    ]
    args.append(str(destination))
    code = run_command(args, job)
    job["cut_duration"] = None
    if code != 0 or not destination.exists():
        raise RuntimeError("ffmpeg couldn't write that clip.")
    return destination


def probe_seconds(path: Path) -> float | None:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_kwargs(),
    )
    try:
        return float((result.stdout or "").strip())
    except ValueError:
        return None


def duration_of(path: Path) -> str:
    seconds = probe_seconds(path)
    if seconds is None:
        return ""
    minutes, secs = divmod(int(round(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def run_job(job: dict) -> None:
    global busy, current_job_id
    started = time.perf_counter()
    job_id = job["id"]
    clipper_log.write("job", f"begin clips={len(job['clips'])}", job_id)
    work = ROOT / "_work" / job["id"]
    work.mkdir(parents=True, exist_ok=True)
    grouped: dict[tuple[str, str, str], list[int]] = {}
    try:
        for index, clip in enumerate(job["clips"]):
            grouped.setdefault((clip["url"], clip["format"], clip["quality"]), []).append(index)
        for (url, kind, quality), indexes in grouped.items():
            if not job_is_current(job):
                return
            for index in indexes:
                mark(job, index, "downloading", "Downloading the video")
            source_dir = work / uuid.uuid4().hex
            source_dir.mkdir()
            try:
                with lock:
                    job["progress"] = 0
                    job["progress_text"] = "Starting download…"
                remember(job, f"Downloading {url}")
                group = [job["clips"][index] for index in indexes]
                window = download_window(group)
                source = download_source(url, kind, quality, source_dir, job, group)
            except Exception as error:
                message = str(error)
                for index in indexes:
                    mark(job, index, "error", message)
                continue
            length = probe_seconds(source)
            origin = section_origin(window, length)
            span_limit = (origin + length) if length is not None else None
            size = source.stat().st_size if source.exists() else 0
            clipper_log.write(
                "download",
                f"got {source.name} bytes={size} duration={length} origin={origin} window={window}",
                job["id"],
            )
            for index in indexes:
                clip = job["clips"][index]
                mark(job, index, "saving", "Saving the clip")
                try:
                    if length is None or span_limit is None:
                        raise ValueError("Couldn't read how long that video is.")
                    check_span(
                        clip.get("mark_start", clip["start"]),
                        clip.get("mark_end", clip["end"]),
                        span_limit,
                        clip["name"] or "This clip",
                    )
                    shifted_start = None if clip["start"] is None else clip["start"] - origin
                    shifted_end = None if clip["end"] is None else clip["end"] - origin
                    clip["start"], clip["end"] = clamp_span(shifted_start, shifted_end, length)
                    with lock:
                        job["progress"] = 100
                        job["progress_text"] = "Saving the clip"
                    destination = export_clip(source, clip, job)
                    produced.add(str(destination.resolve()))
                    saved_length = duration_of(destination)
                    detail = f"Saved {destination.name}"
                    if saved_length:
                        detail += f" ({saved_length})"
                    mark(job, index, "done", detail, str(destination))
                    remember(job, detail + f" -> {destination}")
                except Exception as error:
                    mark(job, index, "error", str(error))
                    remember(job, f"Failed: {error}")
        with lock:
            if current_job_id != job["id"]:
                return
            states = {clip["state"] for clip in job["clips"]}
            if states <= {"done"}:
                job["status"] = "done"
            elif "done" in states:
                job["status"] = "finished with errors"
            else:
                job["status"] = "error"
                job["error"] = "None of the clips were saved."
    except Exception as error:
        with lock:
            if current_job_id != job["id"]:
                return
            job["status"] = "error"
            job["error"] = str(error)
        remember(job, str(error))
    finally:
        clipper_log.write(
            "job",
            f"end status={job.get('status')} error={job.get('error') or ''} after {time.perf_counter() - started:.2f}s",
            job_id,
        )
        shutil.rmtree(work, ignore_errors=True)
        with lock:
            if current_job_id == job["id"]:
                busy = False
                current_job_id = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def apply_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(code)
            self.apply_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.apply_cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1_000_000:
            raise ValueError("That request is too large.")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("The page sent something this server didn't understand.")
        return data

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            page = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.apply_cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return
        if path == "/api/shutdown":
            clipper_log.write("http", "GET /api/shutdown")
            self.send_json(200, {"ok": True})
            terminate_server()
            return
        if path == "/api/health":
            self.send_json(200, tool_status() | {"presets": {key: str(value) for key, value in PRESETS.items()}})
            return
        if path == "/api/folder":
            file = ROOT / "host" / "last_folder.txt"
            picked = file.read_text(encoding="utf-8").strip() if file.exists() else ""
            self.send_json(200, {"path": picked})
            return
        if path.startswith("/api/jobs/"):
            job_id = path.removeprefix("/api/jobs/")
            with lock:
                job = jobs.get(job_id)
                payload = public_job(job) if job else None
            if payload is None:
                self.send_json(404, {"error": "That download is no longer here."})
                return
            self.send_json(200, payload)
            return
        self.send_json(404, {"error": f"Clipper has no page at {path}."})

    def do_POST(self) -> None:
        global busy, current_job_id
        path = urlparse(self.path).path
        try:
            data = self.read_json()
        except (json.JSONDecodeError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
            return
        if path == "/api/log":
            clipper_log.write(str(data.get("source") or "ext"), str(data.get("message") or ""), str(data.get("job_id") or ""))
            self.send_json(200, {"ok": True})
            return
        if path == "/api/shutdown":
            clipper_log.write("http", "POST /api/shutdown")
            self.send_json(200, {"ok": True})
            terminate_server()
            return
        if path == "/api/jobs":
            raw_clips = data.get("clips")
            if not isinstance(raw_clips, list) or not raw_clips:
                self.send_json(400, {"error": "Add at least one clip."})
                return
            missing = [name for name, ok in tool_status().items() if not ok]
            if missing:
                self.send_json(400, {"error": "Missing " + ", ".join(missing) + " on this computer."})
                return
            try:
                clips = []
                for index, raw in enumerate(raw_clips):
                    clips.extend(clean_entry(raw, index))
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
                return
            if len(clips) > MAX_CLIPS:
                self.send_json(400, {"error": f"Save up to {MAX_CLIPS} parts at a time."})
                return
            for clip in clips:
                clip["folder"] = str(clip["folder"])
                if clip["name"]:
                    existing = destination_for(clip["folder"], clip["name"], clip["format"])
                    if existing.exists() and clip.get("name_conflict") != "number":
                        self.send_json(
                            409,
                            {
                                "error": f"{clip['name']}: a file with that name is already in the folder.",
                                "code": "name_taken",
                                "path": str(existing),
                            },
                        )
                        return
            job_id = uuid.uuid4().hex[:12]
            job = {
                "id": job_id,
                "status": "running",
                "error": "",
                "clips": clips,
                "log": [],
                "progress": 0,
                "progress_text": "Starting download…",
            }
            previous = None
            with lock:
                if busy and current_job_id and current_job_id in jobs:
                    previous = jobs[current_job_id]
                busy = True
                current_job_id = job_id
                jobs[job_id] = job
            if previous is not None and previous is not job:
                abandon_job(previous, "Stopped so the new clip could start.")
                stop_active_process()
            clipper_log.write(
                "http",
                "POST /api/jobs "
                + "; ".join(
                    f"{clip.get('start')}-{clip.get('end')} {clip.get('quality')} {clip.get('name') or '(title)'}"
                    for clip in clips
                ),
                job_id,
            )
            threading.Thread(target=run_job, args=(job,), daemon=True).start()
            self.send_json(200, {"id": job_id})
            return
        if path == "/api/exists":
            try:
                folder = resolve_folder(str(data.get("folder") or ""))
                name = str(data.get("name") or "").strip()
                kind = str(data.get("format") or "mp4").lower()
                if kind not in KNOWN_FORMATS:
                    raise ValueError("Format must be mp4.")
                if not name:
                    self.send_json(200, {"exists": False, "path": ""})
                    return
                path_on_disk = destination_for(folder, name, kind)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
                return
            self.send_json(200, {"exists": path_on_disk.exists(), "path": str(path_on_disk)})
            return
        if path == "/api/browse":
            if not browse_lock.acquire(blocking=False):
                self.send_json(409, {"error": "The folder menu is already open."})
                return
            initial = str(data.get("folder") or "")
            try:
                try:
                    chosen = subprocess.run(
                        [sys.executable, str(ROOT / "server.py"), "--browse", initial],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        **hidden_kwargs(),
                    )
                except OSError as error:
                    self.send_json(500, {"error": str(error)})
                    return
                if chosen.returncode != 0:
                    detail = (chosen.stderr or "Couldn't open the folder menu.").strip()
                    self.send_json(500, {"error": detail})
                    return
                picked = chosen.stdout.strip()
                if picked:
                    try:
                        (ROOT / "host" / "last_folder.txt").write_text(picked, encoding="utf-8")
                    except OSError:
                        pass
                self.send_json(200, {"path": picked})
            finally:
                browse_lock.release()
            return
        if path == "/api/reveal":
            target = str(Path(str(data.get("path") or "")).resolve())
            with lock:
                allowed = target in produced
            if not allowed or not Path(target).exists():
                self.send_json(404, {"error": "That file isn't one this page just saved."})
                return
            subprocess.Popen(["explorer", f"/select,{target}"])
            self.send_json(200, {"ok": True})
            return
        self.send_json(404, {"error": f"Clipper has no page at {path}."})


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--browse":
        sys.stdout.write(open_dialog(sys.argv[2] if len(sys.argv) > 2 else ""))
        return
    standby = len(sys.argv) > 1 and sys.argv[1] == "--standby"
    url = f"http://{HOST}:{PORT}"
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        try:
            import urllib.request

            with urllib.request.urlopen(url + "/api/health", timeout=1):
                if not standby:
                    print(f"Clipper is already open at {url}")
                    webbrowser.open(url)
                return
        except Exception:
            if not standby:
                print(f"Port {PORT} is already being used by another program.")
            sys.exit(1)
    if not standby:
        print(f"Clipper is open at {url}")
        webbrowser.open(url)
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    kill_stray_downloads()
    clipper_log.write("server", f"listening {url} pid={os.getpid()} standby={standby}")
    atexit.register(lambda: PID_FILE.unlink(missing_ok=True))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if not standby:
            print("\nStopped.")
    finally:
        PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
