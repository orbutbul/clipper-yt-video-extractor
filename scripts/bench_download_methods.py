"""One-off speed bench: native DASH vs section DASH vs section HLS.

Runs 3 methods x 3 video lengths x 3 clip lengths x 3 trials.
Downloads are strictly one-at-a-time so every method gets the same
network and CPU. Jobs are round-robined across methods so YouTube
throttle is shared fairly instead of batching one method first.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "scripts" / "_bench_out"
WORK_ROOT = OUT_DIR / "work"
RESULTS_PATH = OUT_DIR / "results.jsonl"
SUMMARY_PATH = OUT_DIR / "summary.json"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDLE_LIMIT = 18 * 60
JOB_TIMEOUT = 18 * 60
FORMAT_1080 = (
    "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba[ext=m4a]/b"
)
YT_DLP = [sys.executable, "-u", "-m", "yt_dlp"]
BASE_FLAGS = [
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

VIDEOS = [
    {
        "label": "2min",
        "url": "https://www.youtube.com/watch?v=XqZsoesa55w",
        "expect_s": 136,
        "clip_start": 30.0,
    },
    {
        "label": "15min",
        "url": "https://www.youtube.com/watch?v=eRsGyueVLvQ",
        "expect_s": 888,
        "clip_start": 300.0,
    },
    {
        "label": "45min",
        "url": "https://www.youtube.com/watch?v=P9JzUubM86w",
        "expect_s": 2926,
        "clip_start": 900.0,
    },
]
CLIP_LENS = [3.0, 10.0, 30.0]
TRIALS = 3
METHODS = [
    {
        "id": "native_full",
        "label": "native DASH (full file)",
        "extra": [],
        "sections": False,
    },
    {
        "id": "sections_dash",
        "label": "sections DASH",
        "extra": [],
        "sections": True,
    },
    {
        "id": "sections_hls",
        "label": "sections HLS",
        "extra": ["-S", "proto:m3u8"],
        "sections": True,
    },
]

MIB = re.compile(r"\[download\]\s+100%\s+of\s+([\d.]+)\s*(KiB|MiB|GiB|B)", re.I)
PROTO = re.compile(r"https?://[^\s]+\.(m3u8)|manifest/hls|itag=", re.I)


def hidden_kwargs() -> dict:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    info = None
    if os.name == "nt":
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0
    return {
        "creationflags": NO_WINDOW,
        "startupinfo": info,
        "env": env,
        "stdin": subprocess.DEVNULL,
    }


def yt_cmd(*extra: str) -> list[str]:
    args = [*YT_DLP, *BASE_FLAGS, *extra]
    browser = os.environ.get("CLIPPER_COOKIES_FROM_BROWSER", "").strip()
    if browser:
        args[len(YT_DLP) : len(YT_DLP)] = ["--cookies-from-browser", browser]
    return args


def kill_tree(process: subprocess.Popen | None) -> None:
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


def watched_bytes(watch: Path | None) -> int:
    if watch is None or not watch.exists():
        return 0
    total = 0
    for path in watch.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return total


def run_logged(args: list[str], log_path: Path, watch: Path | None = None) -> tuple[int, list[str], float]:
    started = time.perf_counter()
    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
        **hidden_kwargs(),
    )
    lines: Queue[str | None] = Queue()
    collected: list[str] = []

    def read_stdout() -> None:
        assert process.stdout is not None
        buf = ""
        try:
            while True:
                chunk = process.stdout.read(256)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", "replace")
                while True:
                    idx_n = buf.find("\n")
                    idx_r = buf.find("\r")
                    cuts = [i for i in (idx_n, idx_r) if i >= 0]
                    if not cuts:
                        break
                    idx = min(cuts)
                    lines.put(buf[:idx])
                    skip = 1
                    if buf[idx] == "\r" and idx + 1 < len(buf) and buf[idx + 1] == "\n":
                        skip = 2
                    buf = buf[idx + skip :]
            if buf.strip():
                lines.put(buf)
        finally:
            lines.put(None)

    Thread(target=read_stdout, daemon=True).start()
    last = time.monotonic()
    prev_bytes = 0
    timed_out = False
    idle = False
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"$ {' '.join(args)}\n")
        while True:
            if time.perf_counter() - started > JOB_TIMEOUT:
                timed_out = True
                kill_tree(process)
                break
            try:
                line = lines.get(timeout=1)
            except Empty:
                grown = watched_bytes(watch)
                if grown > prev_bytes:
                    prev_bytes = grown
                    last = time.monotonic()
                if time.monotonic() - last > IDLE_LIMIT:
                    idle = True
                    kill_tree(process)
                    break
                continue
            if line is None:
                break
            last = time.monotonic()
            text = line.rstrip()
            collected.append(text)
            handle.write(text + "\n")
    try:
        process.wait(timeout=8)
    except Exception:
        kill_tree(process)
    elapsed = time.perf_counter() - started
    code = process.poll()
    if timed_out:
        return 124, collected, elapsed
    if idle:
        return 125, collected, elapsed
    return int(code if code is not None else 1), collected, elapsed


def parse_bytes(lines: list[str], fallback: int) -> int:
    found = 0
    scale = {"B": 1, "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3}
    for line in lines:
        match = MIB.search(line)
        if match:
            found += int(float(match.group(1)) * scale[match.group(2).upper()])
    return found or fallback


def guessed_proto(lines: list[str]) -> str:
    blob = "\n".join(lines[-80:])
    if ".m3u8" in blob.lower() or "manifest/hls" in blob.lower() or "hls" in blob.lower():
        return "hls"
    return "dash"


def probe_seconds(path: Path) -> float | None:
    result = subprocess.run(
        [
            "ffmpeg",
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
    text = (result.stderr or "") + "\n" + (result.stdout or "")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def find_source(work: Path) -> Path | None:
    files = [p for p in work.iterdir() if p.is_file() and not p.name.endswith(".part")]
    if not files:
        return None
    mp4 = [p for p in files if p.suffix.lower() == ".mp4"]
    return max(mp4 or files, key=lambda p: p.stat().st_size)


def ffmpeg_cut(source: Path, dest: Path, start: float, length: float, log_path: Path) -> tuple[int, float]:
    preroll = min(3.0, start)
    args = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-stats",
        "-ss",
        f"{start - preroll:.3f}",
        "-i",
        str(source),
        "-ss",
        f"{preroll:.3f}",
        "-t",
        f"{length:.3f}",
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
        str(dest),
    ]
    code, _lines, elapsed = run_logged(args, log_path, watch=dest.parent)
    return code, elapsed


def row_key(row: dict) -> tuple[str, str, str, int]:
    return (row["method"], row["video"], row["clip"], int(row["trial"]))


def load_rows() -> list[dict]:
    if not RESULTS_PATH.exists():
        return []
    return [json.loads(line) for line in RESULTS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def latest_rows(rows: list[dict]) -> list[dict]:
    latest: dict[tuple[str, str, str, int], dict] = {}
    for row in rows:
        latest[row_key(row)] = row
    return list(latest.values())


def already_done() -> set[tuple[str, str, str, int]]:
    done: set[tuple[str, str, str, int]] = set()
    for row in latest_rows(load_rows()):
        if row.get("ok"):
            done.add(row_key(row))
    return done


def write_row(row: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with RESULTS_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
        handle.flush()
    print(json.dumps(row), flush=True)


def jobs() -> list[dict]:
    planned = []
    for trial in range(1, TRIALS + 1):
        for video in VIDEOS:
            for clip_len in CLIP_LENS:
                for method in METHODS:
                    planned.append(
                        {
                            "trial": trial,
                            "video": video,
                            "clip_len": clip_len,
                            "method": method,
                        }
                    )
    return planned


def run_one(job: dict) -> dict:
    video = job["video"]
    method = job["method"]
    clip_len = float(job["clip_len"])
    start = float(video["clip_start"])
    end = start + clip_len
    tag = f"{method['id']}_{video['label']}_{int(clip_len)}s_t{job['trial']}"
    work = WORK_ROOT / tag
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    log_path = OUT_DIR / "logs" / f"{tag}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    target = work / "source.%(ext)s"
    extra = [
        "-f",
        FORMAT_1080,
        "--merge-output-format",
        "mp4",
        *method["extra"],
    ]
    if method["sections"]:
        extra += ["--download-sections", f"*{start:.3f}-{end:.3f}"]
    args = yt_cmd(*extra, "-o", str(target), video["url"])
    wall0 = time.perf_counter()
    code, lines, download_s = run_logged(args, log_path, watch=work)
    source = find_source(work)
    source_bytes = source.stat().st_size if source else 0
    downloaded = parse_bytes(lines, source_bytes)
    clip_path = work / "clip.mp4"
    cut_s = 0.0
    cut_code = 0
    if code == 0 and source is not None:
        cut_code, cut_s = ffmpeg_cut(source, clip_path, start if not method["sections"] else 0.0, clip_len, log_path)
        if method["sections"]:
            # Section files are already near the window; cut from 0 with requested length.
            pass
    total_s = time.perf_counter() - wall0
    ok = code == 0 and cut_code == 0 and clip_path.exists()
    speed = (downloaded / download_s) if download_s > 0 and downloaded else None
    row = {
        "method": method["id"],
        "method_label": method["label"],
        "video": video["label"],
        "clip": f"{int(clip_len)}s",
        "clip_s": clip_len,
        "trial": job["trial"],
        "ok": ok,
        "yt_code": code,
        "cut_code": cut_code,
        "download_s": round(download_s, 3),
        "cut_s": round(cut_s, 3),
        "total_s": round(total_s, 3),
        "bytes": downloaded,
        "source_bytes": source_bytes,
        "clip_bytes": clip_path.stat().st_size if clip_path.exists() else 0,
        "bytes_per_s": round(speed, 1) if speed else None,
        "mib_per_s": round(speed / (1024 * 1024), 3) if speed else None,
        "proto": guessed_proto(lines),
        "source_duration_s": probe_seconds(source) if source else None,
        "error": None
        if ok
        else (
            "timeout"
            if code == 124
            else "idle"
            if code == 125
            else (next((ln for ln in reversed(lines) if ln), "")[:240] or f"yt={code} cut={cut_code}")
        ),
    }
    shutil.rmtree(work, ignore_errors=True)
    return row


def summarize(rows: list[dict]) -> dict:
    cells: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        key = (row["method"], row["video"], row["clip"])
        cells.setdefault(key, []).append(row)
    grid = []
    for (method, video, clip), group in sorted(cells.items()):
        ok_rows = [r for r in group if r.get("ok") and r.get("bytes_per_s")]
        time_rows = [r for r in group if r.get("ok")]
        def mean(vals: list[float]) -> float | None:
            return round(sum(vals) / len(vals), 3) if vals else None

        grid.append(
            {
                "method": method,
                "video": video,
                "clip": clip,
                "n_ok": len(time_rows),
                "n": len(group),
                "avg_bytes_per_s": mean([r["bytes_per_s"] for r in ok_rows]),
                "avg_mib_per_s": mean([r["mib_per_s"] for r in ok_rows]),
                "avg_total_s": mean([r["total_s"] for r in time_rows]),
                "avg_download_s": mean([r["download_s"] for r in time_rows]),
            }
        )
    return {"cells": grid, "n_rows": len(rows), "n_ok": sum(1 for r in rows if r.get("ok"))}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    done = already_done()
    planned = jobs()
    print(f"planned={len(planned)} already={len(done)} one-at-a-time", flush=True)
    for job in planned:
        key = (job["method"]["id"], job["video"]["label"], f"{int(job['clip_len'])}s", job["trial"])
        if key in done:
            continue
        row = run_one(job)
        write_row(row)
    rows = latest_rows(load_rows())
    summary = summarize(rows)
    SUMMARY_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("BENCH_DONE", json.dumps({"n": len(rows), "ok": summary["n_ok"]}), flush=True)
    return 0 if summary["n_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
