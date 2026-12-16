import json
import shutil
import subprocess
from pathlib import Path

import pytest

import server


def ffmpeg_ok() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def run_ffmpeg(args: list[str]) -> None:
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **server.hidden_kwargs(),
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout or "ffmpeg failed")


def make_source(path: Path, seconds: float = 2.0, height: int = 240, width: int = 320) -> Path:
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100",
            "-t",
            str(seconds),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ]
    )
    return path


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
        **server.hidden_kwargs(),
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or "ffprobe failed")
    return json.loads(result.stdout or "{}")


def export(tmp_path: Path, source: Path, kind: str, quality: str, name: str = "clip") -> Path:
    job = {"id": "export-test", "log": [], "used_paths": set()}
    clip = {
        "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
        "format": kind,
        "quality": quality,
        "start": 0.0,
        "end": 1.2,
        "folder": tmp_path,
        "name": name,
    }
    return server.export_clip(source, clip, job)


@pytest.fixture
def source(tmp_path):
    if not ffmpeg_ok():
        pytest.skip("ffmpeg is not on PATH")
    return make_source(tmp_path / "source.mp4")


def test_mp3_128_bitrate(tmp_path, source):
    saved = export(tmp_path, source, "mp3", "128")
    info = probe(saved)
    bitrate = int(info["format"]["bit_rate"])
    assert saved.suffix == ".mp3"
    assert abs(bitrate - 128000) <= 16000


def test_mp3_320_bitrate(tmp_path, source):
    saved = export(tmp_path, source, "mp3", "320")
    info = probe(saved)
    bitrate = int(info["format"]["bit_rate"])
    assert abs(bitrate - 320000) <= 40000
    assert bitrate > 200000


def test_mp4_keeps_source_height(tmp_path, source):
    saved = export(tmp_path, source, "mp4", "480")
    info = probe(saved)
    heights = [int(stream["height"]) for stream in info["streams"] if stream.get("codec_type") == "video"]
    assert heights == [240]
    codecs = {stream.get("codec_name") for stream in info["streams"]}
    assert "h264" in codecs


def test_mov_container(tmp_path, source):
    saved = export(tmp_path, source, "mov", "720")
    assert saved.suffix == ".mov"
    info = probe(saved)
    codecs = {stream.get("codec_name") for stream in info["streams"]}
    assert "h264" in codecs
    kinds = {stream.get("codec_type") for stream in info["streams"]}
    assert "video" in kinds and "audio" in kinds


def test_wav_sample_rate(tmp_path, source):
    saved = export(tmp_path, source, "wav", "48000")
    info = probe(saved)
    rates = [int(stream["sample_rate"]) for stream in info["streams"] if stream.get("sample_rate")]
    assert 48000 in rates
    codecs = {stream.get("codec_name") for stream in info["streams"]}
    assert "pcm_s16le" in codecs


def test_duplicate_names_halt(tmp_path, source):
    first = export(tmp_path, source, "mp4", "480", name="same")
    job = {"id": "export-test", "log": [], "used_paths": {str(first).lower()}}
    clip = {
        "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
        "format": "mp4",
        "quality": "480",
        "start": 0.0,
        "end": 1.0,
        "folder": tmp_path,
        "name": "same",
        "name_conflict": "stop",
    }
    with pytest.raises(ValueError, match="already in the folder"):
        server.export_clip(source, clip, job)
