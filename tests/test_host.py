import importlib.util
import subprocess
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

    monkeypatch.setattr(host, "SHOW_DOWNLOAD_CONSOLE", False)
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
    assert "--job" in started["args"]
    assert "--console" not in started["args"]
    assert (tmp_path / f"job-{reply['id']}.json").exists()


def test_host_save_can_show_a_console(monkeypatch, tmp_path):
    new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    if not new_console:
        pytest.skip("console windows are a Windows feature")
    host = load_host()
    started = {}

    def fake_popen(args, **kwargs):
        started["args"] = list(args)
        started["flags"] = kwargs.get("creationflags") or 0
        return None

    monkeypatch.setattr(host, "SHOW_DOWNLOAD_CONSOLE", True)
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
    assert started["args"][-1] == "--console"
    new_console = getattr(host.subprocess, "CREATE_NEW_CONSOLE", 0)
    assert new_console and started["flags"] & new_console
    assert started["flags"] & getattr(host.subprocess, "CREATE_NO_WINDOW", 0) == 0


def test_host_browse_starts_visible_picker(monkeypatch, tmp_path):
    host = load_host()
    started = {}
    result = tmp_path / "picked.txt"
    result.write_text(str(tmp_path), encoding="utf-8")

    class FakeProc:
        def poll(self):
            return 0

    def fake_popen(args, **kwargs):
        started["args"] = list(args)
        started["flags"] = kwargs.get("creationflags") or 0
        dest = Path(args[3])
        dest.write_text(str(tmp_path), encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(host, "HOST_DIR", tmp_path)
    monkeypatch.setattr(host, "ROOT", tmp_path)
    monkeypatch.setattr(host.subprocess, "Popen", fake_popen)
    reply = host.handle({"action": "browse", "folder": str(tmp_path)})
    assert reply["ok"] is True
    assert reply["path"] == str(tmp_path)
    assert started["args"][1].endswith("pick_folder.py")
    assert started["flags"] & getattr(host.subprocess, "CREATE_NO_WINDOW", 0) == 0


def test_host_reveal_opens_explorer(monkeypatch, tmp_path):
    host = load_host()
    opened = {}
    file = tmp_path / "clip.mp4"
    file.write_bytes(b"x")

    def fake_popen(args, **kwargs):
        opened["args"] = list(args)
        return None

    monkeypatch.setattr(host.subprocess, "Popen", fake_popen)
    reply = host.handle({"action": "reveal", "path": str(file)})
    assert reply["ok"] is True
    assert opened["args"][0] == "explorer"
    assert opened["args"][1].startswith("/select,")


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
