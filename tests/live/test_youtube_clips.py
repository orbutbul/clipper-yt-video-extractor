"""Live Clipper cases against real YouTube videos.

These run the download the same way Clipper does after a save is queued.
They are skipped unless you pass -m live (see scripts/run-live-tests.ps1).
Files land in a temp folder and are deleted when the suite ends.
"""

import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

import server

CASES = Path(__file__).resolve().parent / "cases.json"
STALE_OUTPUT = Path(__file__).resolve().parent / "output"


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))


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
    root = tmp_path_factory.mktemp("clipper-live")
    if STALE_OUTPUT.exists():
        shutil.rmtree(STALE_OUTPUT, ignore_errors=True)
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)
        if STALE_OUTPUT.exists():
            shutil.rmtree(STALE_OUTPUT, ignore_errors=True)


def wait_for_job(job: dict, timeout: float = 240) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if job.get("status") != "running":
            return server.public_job(job)
        time.sleep(1)
    raise AssertionError(f"Clipper was still running after {timeout:.0f}s: {server.public_job(job)}")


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
    if kind == "mp4":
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
    root = clipper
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
        expect_error = case.get("expect_error")
        try:
            clips = server.clips_from_payload(payload["clips"])
        except ValueError as error:
            if expect_error == "rejected":
                assert case["error_match"] in str(error)
                return
            raise

        if expect_error == "rejected":
            raise AssertionError("Clipper accepted a save that should have been rejected")

        job = server.make_job(clips)
        server.begin_job(job)
        worker = threading.Thread(target=server.run_job, args=(job,))
        worker.start()
        finished = wait_for_job(job)
        worker.join(timeout=5)
        if expect_error == "failed":
            clip = finished["clips"][0]
            assert clip["state"] == "error", clip
            assert case["error_match"] in (clip.get("message") or "")
            return

        assert len(finished["clips"]) == len(parts)
        for clip, part in zip(finished["clips"], parts, strict=True):
            assert clip["state"] == "done", clip.get("message") or finished.get("error") or "clip failed"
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
