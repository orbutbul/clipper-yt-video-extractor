import importlib.util
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).resolve().parents[1]
HOST_PATH = ROOT / "host" / "host.py"


def load_host():
    spec = importlib.util.spec_from_file_location("clipper_host", HOST_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_host_ping_is_ready():
    host = load_host()
    reply = host.handle({"action": "ping"})
    assert reply["ok"] is True
    assert reply["ready"] is True


def test_host_save_starts_job_script(monkeypatch, tmp_path):
    host = load_host()
    started = {}

    def fake_popen(args, **kwargs):
        started["args"] = list(args)
        return None

    monkeypatch.setattr(host, "stop_download", lambda: None)
    monkeypatch.setattr(host, "JOB_FILE", tmp_path / "job.json")
    monkeypatch.setattr(host, "HOST_DIR", tmp_path)
    monkeypatch.setattr(host.subprocess, "Popen", fake_popen)
    reply = host.handle(
        {
            "action": "save",
            "clip": {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "parts": [{"name": "zoo", "start": "0:00", "end": "+2"}],
            },
        }
    )
    assert reply["ok"] is True
    assert reply["id"]
    assert started["args"][-2] == "--job"
    assert (tmp_path / f"job-{reply['id']}.json").exists()


def test_clips_from_payload_reads_times(tmp_path):
    clips = server.clips_from_payload(
        [
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "name": "zoo",
                "start": "0:01",
                "end": "0:04",
            }
        ]
    )
    assert clips[0]["start"] == 1.0
    assert clips[0]["end"] == 4.0
