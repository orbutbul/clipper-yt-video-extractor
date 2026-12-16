"""Live Clipper cases against real YouTube videos.

These hit the local server the same way the web UI and Firefox add-on do.
They are skipped unless you pass -m live (see scripts/run-live-tests.ps1).
Files land in a temp folder and are deleted when the suite ends.
"""

import json
import shutil
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server

CASES = Path(__file__).resolve().parent / "cases.json"
STALE_OUTPUT = Path(__file__).resolve().parent / "output"


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))


def request(method: str, url: str, payload: dict | None = None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=30) as response:
            return response.status, json.loads(response.read().decode())
    except HTTPError as error:
        body = error.read().decode()
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"error": body}
        return error.code, parsed


def probe(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,bit_rate:stream=codec_type,codec_name,height,sample_rate,bit_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or "ffprobe failed")
    return json.loads(result.stdout or "{}")


def case_parts(case: dict) -> list[dict]:
    if case.get("parts"):
        return list(case["parts"])
    return [
        {
            "name": case.get("name") or "",
            "start": case.get("start") or "",
            "end": case.get("end") or "",
            "expect_seconds": case.get("expect_seconds"),
            "tolerance": case.get("tolerance", 0.8),
            "need_video": case.get("need_video", False),
            "need_audio": case.get("need_audio", False),
            "expect_filename": case.get("expect_filename"),
        }
    ]


@pytest.fixture(scope="module")
def clipper(tmp_path_factory):
    missing = [name for name, ok in server.tool_status().items() if not ok]
    if missing:
        pytest.skip("Missing " + ", ".join(missing))
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe is not on PATH")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    root = tmp_path_factory.mktemp("clipper-live")
    if STALE_OUTPUT.exists():
        shutil.rmtree(STALE_OUTPUT, ignore_errors=True)
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", root
    finally:
        httpd.shutdown()
        httpd.server_close()
        shutil.rmtree(root, ignore_errors=True)
        if STALE_OUTPUT.exists():
            shutil.rmtree(STALE_OUTPUT, ignore_errors=True)


def wait_for_job(base: str, job_id: str, timeout: float = 240) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        status, last = request("GET", f"{base}/api/jobs/{job_id}")
        if status != 200:
            raise AssertionError(last.get("error") or f"job {job_id} disappeared")
        if last.get("status") != "running":
            return last
        time.sleep(1)
    raise AssertionError(f"Clipper was still running after {timeout:.0f}s: {last}")


def assert_quality(saved: Path, info: dict, case: dict, part: dict) -> None:
    kind = case["format"]
    streams = info.get("streams") or []
    kinds = {stream.get("codec_type") for stream in streams}
    codecs = {stream.get("codec_name") for stream in streams}
    if part.get("need_video"):
        assert "video" in kinds, f"{saved.name} has no video"
    if part.get("need_audio"):
        assert "audio" in kinds, f"{saved.name} has no audio"
    assert saved.suffix.lower() == f".{kind}"
    if kind == "mp3":
        assert "mp3" in codecs
    if kind == "wav":
        assert "pcm_s16le" in codecs
    if kind in {"mp4", "mov"}:
        assert "h264" in codecs
    height_max = case.get("expect_height_max")
    if height_max:
        heights = [int(stream["height"]) for stream in streams if stream.get("codec_type") == "video" and stream.get("height")]
        assert heights, f"{saved.name} has no video height"
        assert max(heights) <= int(height_max), f"{saved.name} is {max(heights)}p, wanted ≤ {height_max}"
    expected_rate = case.get("expect_sample_rate") or part.get("expect_sample_rate")
    if expected_rate:
        rates = [int(stream["sample_rate"]) for stream in streams if stream.get("sample_rate")]
        assert expected_rate in rates, f"{saved.name} sample rate {rates}, wanted {expected_rate}"
    expected_bitrate = case.get("expect_bitrate") or part.get("expect_bitrate")
    if expected_bitrate:
        raw = (info.get("format") or {}).get("bit_rate")
        bitrate = int(raw) if raw else 0
        if not bitrate:
            audio_rates = [int(stream["bit_rate"]) for stream in streams if stream.get("codec_type") == "audio" and stream.get("bit_rate")]
            bitrate = audio_rates[0] if audio_rates else 0
        slack = expected_bitrate * 0.12
        assert abs(bitrate - expected_bitrate) <= slack, (
            f"{saved.name} bitrate {bitrate}, wanted {expected_bitrate} ± {slack:.0f}"
        )


@pytest.mark.live
@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
def test_clipper_saves_expected_youtube_clip(clipper, case):
    base, root = clipper
    folder = root / case["id"]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    folder_value = f'"{folder}"' if case.get("quoted_folder") else str(folder)
    parts = case_parts(case)

    payload = {
        "clips": [
            {
                "url": case["url"],
                "format": case["format"],
                "quality": case["quality"],
                "folder": folder_value,
                "parts": [{"name": part["name"], "start": part.get("start") or "", "end": part.get("end") or ""} for part in parts],
            }
        ]
    }
    try:
        status, body = request("POST", f"{base}/api/jobs", payload)
        if status == 409:
            time.sleep(2)
            status, body = request("POST", f"{base}/api/jobs", payload)

        expect_error = case.get("expect_error")
        if expect_error == "rejected":
            assert status == 400, body
            assert case["error_match"] in body.get("error", "")
            return

        assert status == 200, body.get("error") or status
        job = wait_for_job(base, body["id"])
        if expect_error == "failed":
            clip = job["clips"][0]
            assert clip["state"] == "error", clip
            assert case["error_match"] in (clip.get("message") or "")
            return

        assert len(job["clips"]) == len(parts)
        for clip, part in zip(job["clips"], parts, strict=True):
            assert clip["state"] == "done", clip.get("message") or job.get("error") or "clip failed"
            saved = Path(clip["path"])
            assert saved.exists(), f"missing {saved}"
            assert saved.stat().st_size > 1000
            if part.get("expect_filename"):
                assert saved.name == part["expect_filename"]
            info = probe(saved)
            duration = float(info["format"]["duration"])
            expected = part.get("expect_seconds")
            if expected is not None:
                tolerance = part.get("tolerance", 0.8)
                assert abs(duration - expected) <= tolerance, (
                    f"{saved.name} is {duration:.3f}s, expected {expected}s ± {tolerance}"
                )
            assert_quality(saved, info, case, part)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
