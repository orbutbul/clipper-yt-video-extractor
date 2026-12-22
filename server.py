"""Download and cut YouTube clips with yt-dlp and ffmpeg."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from queue import Empty, Queue
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DOWNLOADS = Path.home() / "Downloads"
CLIP_DIR = ROOT / "clips"
PRESETS = {
    "mp4": CLIP_DIR,
    "mp3": CLIP_DIR,
}
KNOWN_FORMATS = frozenset({"mp4", "mp3"})
VIDEO_FORMATS = {
    "best": "bv*[vcodec^=avc1]+ba[ext=m4a]/bv*+ba/b",
    "1080": "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba[ext=m4a]/b",
    "720": "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720]+ba[ext=m4a]/b",
    "480": "bv*[height<=480][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=480]+ba[ext=m4a]/b",
}
AUDIO_BITRATES = {"best": "320k", "320": "320k", "192": "192k", "128": "128k"}


def default_quality(kind: str) -> str:
    return "best" if kind == "mp3" else "1080"


def quality_allowed(kind: str, quality: str) -> bool:
    if kind == "mp3":
        return quality in AUDIO_BITRATES
    return kind == "mp4" and quality in VIDEO_FORMATS


DOWNLOAD_MODES = frozenset({"auto", "native", "hls"})
LONG_VIDEO_S = 10 * 60
HLS_CLIP_MAX_S = 45.0
HLS_CLIP_RATIO = 0.08
PLAYER_FALLBACK = ["--extractor-args", "youtube:player_client=tv,android_vr,web"]
MAX_CLIPS = 40
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
console_output = False
HIDDEN_BIN = ROOT / "hidden-bin"
TOOLS_DIR = ROOT / "tools"
JOB_FILE = ROOT / "host" / "job.json"
YTDLP_RELEASES = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
YTDLP_DOWNLOAD = "https://github.com/yt-dlp/yt-dlp/releases/download/{version}/{asset}"
YTDLP_SUMS = "https://github.com/yt-dlp/yt-dlp/releases/download/{version}/SHA2-256SUMS"
_ytdlp_lock = threading.Lock()
_ytdlp_state = {
    "current": "",
    "latest": "",
    "available": False,
    "checking": False,
    "updating": False,
    "message": "",
}
YT_DLP_FLAGS = [
    "--no-update",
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


def user_tools_dir() -> Path:
    override = os.environ.get("CLIPPER_USER_TOOLS", "").strip()
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA", "").strip()
    if base:
        return Path(base) / "Clipper" / "tools"
    return Path.home() / ".clipper" / "tools"


def tool_filename(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def ytdlp_release_asset() -> str:
    if os.name == "nt":
        return "yt-dlp.exe"
    if sys.platform == "darwin":
        return "yt-dlp_macos"
    return "yt-dlp"


def tool_file(name: str) -> Path | None:
    filename = tool_filename(name)
    if name == "yt-dlp":
        updated = user_tools_dir() / filename
        if updated.is_file():
            return updated
    bundled = TOOLS_DIR / filename
    if bundled.is_file():
        return bundled
    found = shutil.which(name)
    return Path(found) if found else None


def tool_exe(name: str) -> str:
    path = tool_file(name)
    return str(path) if path else name


def yt_dlp_bin() -> list[str]:
    bundled = tool_file("yt-dlp")
    if bundled is not None:
        return [str(bundled)]
    return [sys.executable, "-u", "-m", "yt_dlp"]


def js_runtime_args() -> list[str]:
    qjs = tool_file("qjs")
    if qjs is not None:
        return ["--js-runtimes", f"quickjs:{qjs}"]
    node = tool_file("node")
    if node is not None:
        return ["--js-runtimes", f"node:{node}"]
    return ["--js-runtimes", "node"]


def js_runtime_ready() -> bool:
    return tool_file("qjs") is not None or tool_file("node") is not None


def yt_dlp_flags() -> list[str]:
    return ["--no-update", *js_runtime_args(), *YT_DLP_FLAGS[1:]]


def yt_dlp_available() -> bool:
    if tool_file("yt-dlp") is not None:
        return True
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False
    return True


def yt_dlp_command(*extra: str) -> list[str]:
    prefix = yt_dlp_bin()
    args = [*prefix, *yt_dlp_flags(), *extra]
    browser = os.environ.get("CLIPPER_COOKIES_FROM_BROWSER", "").strip()
    if browser:
        args[len(prefix) : len(prefix)] = ["--cookies-from-browser", browser]
    return args


def version_parts(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", value or ""))


def newer_version(latest: str, current: str) -> bool:
    latest_parts = version_parts(latest)
    current_parts = version_parts(current)
    return bool(latest_parts) and latest_parts > current_parts


def yt_dlp_headers() -> dict[str, str]:
    return {
        "User-Agent": "Clipper",
        "Accept": "application/vnd.github+json",
    }


def read_url(url: str, timeout: float = 20) -> bytes:
    request = Request(url, headers=yt_dlp_headers())
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def yt_dlp_version() -> str:
    try:
        result = subprocess.run(
            [*yt_dlp_bin(), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            **hidden_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    return lines[-1] if result.returncode == 0 and lines else ""


def ytdlp_status() -> dict:
    with _ytdlp_lock:
        state = dict(_ytdlp_state)
    if not state["current"] and not state["checking"] and not state["updating"]:
        current = yt_dlp_version()
        return set_ytdlp_state(current=current)
    return state


def set_ytdlp_state(**changes: object) -> dict:
    with _ytdlp_lock:
        _ytdlp_state.update(changes)
        return dict(_ytdlp_state)


def latest_ytdlp_release() -> dict:
    payload = json.loads(read_url(YTDLP_RELEASES).decode("utf-8"))
    version = str(payload.get("tag_name") or "").strip()
    if not version:
        raise RuntimeError("GitHub did not report a yt-dlp version.")
    assets = {
        str(item.get("name") or ""): str(item.get("browser_download_url") or "")
        for item in payload.get("assets") or []
        if isinstance(item, dict)
    }
    asset = ytdlp_release_asset()
    exe_url = assets.get(asset) or YTDLP_DOWNLOAD.format(version=version, asset=asset)
    sums_url = assets.get("SHA2-256SUMS") or YTDLP_SUMS.format(version=version)
    if not exe_url.startswith("https://github.com/yt-dlp/yt-dlp/"):
        raise RuntimeError("The yt-dlp download link was not the official release.")
    return {"version": version, "exe_url": exe_url, "sums_url": sums_url}


def expected_ytdlp_hash(sums_text: str) -> str:
    asset = ytdlp_release_asset()
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].endswith(asset):
            return parts[0].lower()
    raise RuntimeError(f"The yt-dlp checksum list did not include {asset}.")


def check_yt_dlp_update() -> dict:
    set_ytdlp_state(checking=True, message="")
    try:
        current = yt_dlp_version()
        latest = latest_ytdlp_release()["version"]
        available = newer_version(latest, current)
        message = f"yt-dlp {latest} is available." if available else ""
        return set_ytdlp_state(
            current=current,
            latest=latest,
            available=available,
            checking=False,
            message=message,
        )
    except Exception:
        current = yt_dlp_version()
        return set_ytdlp_state(current=current, checking=False, available=False)


def download_busy() -> bool:
    with lock:
        return bool(busy)


def update_yt_dlp() -> dict:
    if download_busy():
        return set_ytdlp_state(updating=False, message="Wait for the current save to finish, then update yt-dlp.")
    set_ytdlp_state(updating=True, message="Updating yt-dlp…")
    folder = user_tools_dir()
    folder.mkdir(parents=True, exist_ok=True)
    installed = tool_filename("yt-dlp")
    part = folder / f"{installed}.part"
    target = folder / installed
    previous = folder / f"{installed}.prev"
    try:
        release = latest_ytdlp_release()
        current = yt_dlp_version()
        if current and not newer_version(release["version"], current):
            return set_ytdlp_state(
                current=current,
                latest=release["version"],
                available=False,
                updating=False,
                message="yt-dlp is already up to date.",
            )
        sums = read_url(release["sums_url"], timeout=30).decode("utf-8", errors="replace")
        expected = expected_ytdlp_hash(sums)
        data = read_url(release["exe_url"], timeout=120)
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            raise RuntimeError("The downloaded yt-dlp file did not match the official checksum.")
        part.write_bytes(data)
        if os.name != "nt":
            part.chmod(part.stat().st_mode | 0o111)
        checked = subprocess.run(
            [str(part), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            **hidden_kwargs(),
        )
        version = (checked.stdout or "").strip().splitlines()
        if checked.returncode != 0 or not version:
            raise RuntimeError("The downloaded yt-dlp file did not start.")
        if target.is_file():
            shutil.copy2(target, previous)
        elif tool_file("yt-dlp") is not None:
            current_file = tool_file("yt-dlp")
            if current_file is not None and current_file.is_file():
                shutil.copy2(current_file, previous)
        os.replace(part, target)
        return set_ytdlp_state(
            current=version[-1].strip(),
            latest=release["version"],
            available=False,
            updating=False,
            message=f"yt-dlp {version[-1].strip()} is ready.",
        )
    except Exception as error:
        if part.exists():
            part.unlink(missing_ok=True)
        return set_ytdlp_state(updating=False, message=str(error) or "yt-dlp could not be updated.")


def start_yt_dlp_update() -> dict:
    if download_busy():
        return set_ytdlp_state(message="Wait for the current save to finish, then update yt-dlp.")
    with _ytdlp_lock:
        if _ytdlp_state["updating"]:
            return dict(_ytdlp_state)
        _ytdlp_state["updating"] = True
        _ytdlp_state["message"] = "Updating yt-dlp…"
    threading.Thread(target=update_yt_dlp, daemon=True).start()
    return ytdlp_status()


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


def download_arg_sets(quality: str, method: str, clips: list[dict] | None, kind: str = "mp4") -> list[list[str]]:
    if kind == "mp3":
        fmt = ["-f", "ba[ext=m4a]/ba"]
    else:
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
        [*yt_dlp_bin(), "--rm-cache-dir"],
        capture_output=True,
        **hidden_kwargs(),
    )

lock = threading.Lock()
download_gate = threading.Lock()
jobs: dict[str, dict] = {}
busy = False
current_job_id: str | None = None
active_process: subprocess.Popen | None = None


TOOL_LABELS = (
    ("yt_dlp", "yt-dlp"),
    ("ffmpeg", "ffmpeg"),
    ("js_runtime", "QuickJS"),
)


def tool_status() -> dict:
    return {
        "yt_dlp": yt_dlp_available(),
        "ffmpeg": tool_file("ffmpeg") is not None,
        "js_runtime": js_runtime_ready(),
    }


def missing_tool_names() -> list[str]:
    status = tool_status()
    return [label for key, label in TOOL_LABELS if not status.get(key)]


def missing_tools_message() -> str:
    missing = missing_tool_names()
    if not missing:
        return ""
    if len(missing) == 1:
        names = missing[0]
    elif len(missing) == 2:
        names = f"{missing[0]} and {missing[1]}"
    else:
        names = ", ".join(missing[:-1]) + f", and {missing[-1]}"
    return f"Clipper is missing {names}. Reinstall Clipper, or put those tools in the tools folder."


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
FFMPEG_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
NAME_CONFLICTS = frozenset({"ask", "stop", "number"})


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
        raise ValueError(f"{label} must be mp4 or mp3.")
    quality = str(raw.get("quality") or default_quality(kind))
    if not quality_allowed(kind, quality):
        raise ValueError(f"{label} has a quality this page doesn't know.")
    folder = resolve_folder(str(raw.get("folder") or PRESETS[kind]))
    policy = str(raw.get("name_conflict") or "ask").lower()
    if policy not in NAME_CONFLICTS:
        raise ValueError(f"{label}: name conflict must be ask, stop, or number.")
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


def public_job(job: dict) -> dict:
    return {
        "id": job.get("id") or "",
        "status": job.get("status") or "running",
        "error": job.get("error") or "",
        "clips": [
            {
                "name": clip.get("name") or "Untitled",
                "state": clip.get("state") or "queued",
                "message": clip.get("message") or "",
                "path": clip.get("path") or "",
            }
            for clip in job.get("clips") or []
        ],
        "log": (job.get("log") or [])[-80:],
        "progress": job.get("progress"),
        "progress_text": job.get("progress_text") or "",
    }


def persist_job(job: dict | None) -> None:
    if not job:
        return
    try:
        JOB_FILE.parent.mkdir(parents=True, exist_ok=True)
        JOB_FILE.write_text(json.dumps(public_job(job)), encoding="utf-8")
    except OSError:
        pass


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
    persist_job(job)
    if console_output and text:
        print(text, flush=True)


def mark(job: dict, index: int, state: str, message: str, path: str = "") -> None:
    with lock:
        clip = job["clips"][index]
        clip["state"] = state
        clip["message"] = message
        if path:
            clip["path"] = path
    persist_job(job)
    if console_output and message:
        print(message, flush=True)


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
    user_tools = user_tools_dir()
    if user_tools.is_dir():
        parts.append(str(user_tools))
    if TOOLS_DIR.is_dir():
        parts.append(str(TOOLS_DIR))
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
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                creationflags=NO_WINDOW,
            )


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
    stop_active_process()
    kill_stray_downloads()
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
                    kill_process(process)
                    return 1
                if time.monotonic() - last_output > idle_limit:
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
    method = choose_download_method(mode, window, duration)
    if method == "hls":
        remember(job, "Downloading the marked span (HLS)…")
    attempts = download_arg_sets(quality, method, group, kind)
    last_detail = ""
    with download_gate:
        kill_stray_downloads()
        for index, extra in enumerate(attempts):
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
    if kind == "mp3":
        chosen = [path for path in files if path.suffix.lower() in {".m4a", ".webm", ".opus", ".mp3"}]
    else:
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
    holding = PRESETS.get(ext, CLIP_DIR)
    holding.mkdir(parents=True, exist_ok=True)
    if holding.resolve() == folder.resolve():
        written = destination
    else:
        written = holding / destination.name
        number = 2
        while written.exists():
            written = holding / f"{destination.stem} {number}{destination.suffix}"
            number += 1
    start = clip["start"]
    end = clip["end"]
    whole = start is None and end is None
    if ext == "mp4" and whole:
        shutil.copy2(source, written)
        return deliver_clip(written, destination, job)

    span = None if end is None else end - (start or 0)
    if span and span > 0:
        job["cut_duration"] = span
    args = [tool_exe("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error", "-stats", "-progress", "pipe:1"]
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
    if ext == "mp3":
        args += ["-vn", "-c:a", "libmp3lame", "-b:a", AUDIO_BITRATES[clip["quality"]]]
    else:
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
    args.append(str(written))
    code = run_command(args, job)
    job["cut_duration"] = None
    if code != 0 or not written.exists():
        raise RuntimeError("ffmpeg couldn't write that clip.")
    return deliver_clip(written, destination, job)


def deliver_clip(written: Path, destination: Path, job: dict) -> Path:
    if written.resolve() == destination.resolve():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with lock:
        job["progress_text"] = "Moving the clip"
        job.setdefault("log", []).append(f"Moving the clip -> {destination}")
    shutil.move(str(written), str(destination))
    return destination


def parse_ffmpeg_duration(text: str) -> float | None:
    match = FFMPEG_DURATION.search(text or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def probe_seconds(path: Path) -> float | None:
    result = subprocess.run(
        [
            tool_exe("ffmpeg"),
            "-hide_banner",
            "-i",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **hidden_kwargs(),
    )
    return parse_ffmpeg_duration((result.stderr or "") + "\n" + (result.stdout or ""))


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
        persist_job(job)
        shutil.rmtree(work, ignore_errors=True)
        with lock:
            if current_job_id == job["id"]:
                busy = False
                current_job_id = None
        persist_job(job)


class NameTaken(ValueError):
    def __init__(self, message: str, path: str = ""):
        super().__init__(message)
        self.path = path


def clips_from_payload(raw_clips: list) -> list[dict]:
    missing = missing_tools_message()
    if missing:
        raise ValueError(missing)
    if not isinstance(raw_clips, list) or not raw_clips:
        raise ValueError("Add at least one clip.")
    clips: list[dict] = []
    for index, raw in enumerate(raw_clips):
        clips.extend(clean_entry(raw, index))
    if len(clips) > MAX_CLIPS:
        raise ValueError(f"Save up to {MAX_CLIPS} parts at a time.")
    for clip in clips:
        clip["folder"] = str(clip["folder"])
        if clip["name"]:
            existing = destination_for(Path(clip["folder"]), clip["name"], clip["format"])
            if existing.exists() and clip.get("name_conflict") != "number":
                raise NameTaken(f"{clip['name']}: a file with that name is already in the folder.", str(existing))
    return clips


def make_job(clips: list[dict], job_id: str = "") -> dict:
    return {
        "id": job_id or uuid.uuid4().hex[:12],
        "status": "running",
        "error": "",
        "clips": clips,
        "log": [],
        "progress": 0,
        "progress_text": "Starting download…",
    }


def begin_job(job: dict) -> None:
    global busy, current_job_id
    previous = None
    with lock:
        if busy and current_job_id and current_job_id in jobs:
            previous = jobs[current_job_id]
        busy = True
        current_job_id = job["id"]
        jobs[job["id"]] = job
    if previous is not None and previous is not job:
        abandon_job(previous, "Stopped so the new clip could start.")
        stop_active_process()
    persist_job(job)


def run_job_file(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    job_id = str(data.get("id") or "")
    try:
        clips = clips_from_payload(list(data.get("clips") or []))
    except Exception as error:
        job = make_job([], job_id)
        job["status"] = "error"
        job["error"] = str(error)
        job["progress_text"] = str(error)
        job["clips"] = [{"name": "", "state": "error", "message": str(error), "path": ""}]
        persist_job(job)
        return
    job = make_job(clips, job_id)
    if console_output:
        print("Clipper is downloading this clip.", flush=True)
    begin_job(job)
    run_job(job)
    if console_output:
        status = str(job.get("status") or "")
        error = str(job.get("error") or "")
        print(f"Finished: {status} {error}".rstrip(), flush=True)
        print("Press Enter to close this window.", flush=True)
        try:
            input()
        except EOFError:
            pass


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--job":
        global console_output
        console_output = "--console" in sys.argv
        run_job_file(Path(sys.argv[2]))
        return
    print("Start Clipper with Open Clipper.bat. Each save runs server.py --job.")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
