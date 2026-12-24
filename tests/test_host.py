import importlib.util
import os
import subprocess
import time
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


def test_host_token_reads_the_agent_file(tmp_path, monkeypatch):
    host = load_host()
    token = tmp_path / "agent.token"
    token.write_text("secret\n", encoding="utf-8")
    monkeypatch.setattr(host, "token_file", lambda: token)
    assert host.handle({"action": "token"}) == {"ok": True, "token": "secret"}


def test_host_token_missing(tmp_path, monkeypatch):
    host = load_host()
    monkeypatch.setattr(host, "token_file", lambda: tmp_path / "missing")
    reply = host.handle({"action": "token"})
    assert reply["ok"] is False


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


def test_frozen_host_save_starts_clipper_exe(monkeypatch, tmp_path):
    host = load_host()
    started = {}

    def fake_popen(args, **kwargs):
        started["args"] = list(args)
        return None

    binary = tmp_path / "Clipper.exe"
    binary.write_bytes(b"")
    monkeypatch.setattr(host.runtime.sys, "frozen", True, raising=False)
    monkeypatch.setattr(host.runtime.sys, "executable", str(binary))
    monkeypatch.setattr(host, "ROOT", tmp_path)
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
    assert started["args"][0].endswith("Clipper.exe")
    assert started["args"][1] == "--job"


def test_host_save_can_show_a_console(monkeypatch, tmp_path):
    new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    if not new_console:
        pytest.skip("console windows are a Windows feature")
    host = load_host()
    started = {}

    def fake_popen(args, **kwargs):
        started["args"] = args
        started["flags"] = kwargs.get("creationflags") or 0
        started["stdin"] = kwargs.get("stdin")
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
    assert started["args"][1].endswith("open_console.py")
    assert started["args"][2].endswith(".json")
    assert started["stdin"] is subprocess.DEVNULL
    assert started["flags"] & getattr(host.subprocess, "DETACHED_PROCESS", 0)
    assert started["flags"] & getattr(host.subprocess, "CREATE_NO_WINDOW", 0) == 0
    assert started["flags"] & getattr(host.subprocess, "CREATE_NEW_CONSOLE", 0) == 0


def test_agent_window_describes_the_job():
    agent_path = ROOT / "host" / "agent.py"
    spec = importlib.util.spec_from_file_location("clipper_agent_describe", agent_path)
    agent = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(agent)
    assert agent.describe(None)[0] == "Ready"
    assert agent.describe({"ok": True, "status": "running", "clips": [{"state": "downloading", "message": "Downloading the clip"}]})[0] == "Saving…"
    title, body = agent.describe({"ok": True, "status": "done", "clips": [{"state": "done", "message": "Saved zoo.mp4", "path": "C:\\Clips\\zoo.mp4"}]})
    assert title == "Saved"
    assert "zoo.mp4" in body
    assert agent.describe({"ok": True, "status": "error", "error": "Stopped.", "clips": [{"state": "error", "message": "Stopped."}]})[0] == "Not saved"


def test_agent_save_opens_its_own_console(monkeypatch, tmp_path):
    agent_path = ROOT / "host" / "agent.py"
    spec = importlib.util.spec_from_file_location("clipper_agent", agent_path)
    agent = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(agent)
    started = {}

    class Finished:
        def poll(self):
            return 0

    def fake_popen(args, **kwargs):
        started["args"] = list(args)
        started["flags"] = kwargs.get("creationflags") or 0
        started["session"] = bool(kwargs.get("start_new_session"))
        return Finished()

    monkeypatch.setattr(agent, "HOST_DIR", tmp_path)
    monkeypatch.setattr(agent.native, "JOB_FILE", tmp_path / "job.json")
    monkeypatch.setattr(agent.native, "stop_download", lambda: None)
    monkeypatch.setattr(agent.subprocess, "Popen", fake_popen)
    reply = agent.accept_save(
        {
            "clip": {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "parts": [{"name": "zoo", "start": "0:00", "end": "+2"}],
            }
        }
    )
    assert reply["ok"] is True
    deadline = time.time() + 2
    while time.time() < deadline and "args" not in started:
        time.sleep(0.02)
    assert "--console" not in started["args"]
    if os.name == "nt":
        assert started["flags"] & subprocess.CREATE_NO_WINDOW
        assert started["flags"] & subprocess.CREATE_NEW_CONSOLE == 0
    else:
        assert started["session"] is True
    assert (tmp_path / f"job-{reply['id']}.json").exists()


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
        dest = Path(args[-1])
        dest.write_text(str(tmp_path), encoding="utf-8")
        return FakeProc()

    monkeypatch.setattr(host, "HOST_DIR", tmp_path)
    monkeypatch.setattr(host, "ROOT", tmp_path)
    monkeypatch.setattr(host.subprocess, "Popen", fake_popen)
    reply = host.handle({"action": "browse", "folder": str(tmp_path)})
    assert reply["ok"] is True
    assert reply["path"] == str(tmp_path)
    assert "--pick-folder" in started["args"]
    assert started["flags"] & getattr(host.subprocess, "CREATE_NO_WINDOW", 0) == 0


def test_host_reveal_opens_folder(monkeypatch, tmp_path):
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
    if os.name == "nt":
        assert opened["args"][0] == "explorer"
        assert opened["args"][1].startswith("/select,")
    else:
        assert opened["args"][:2] == ["open", "-R"]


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


def test_place_file_numbers_a_taken_name(tmp_path):
    agent_path = ROOT / "host" / "agent.py"
    spec = importlib.util.spec_from_file_location("clipper_agent_place", agent_path)
    agent = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(agent)
    source = tmp_path / "hold" / "zoo.mp4"
    source.parent.mkdir()
    source.write_bytes(b"clip")
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "zoo.mp4").write_bytes(b"old")
    moved = Path(agent.place_file(str(source), str(dest)))
    assert moved == dest / "zoo 2.mp4"
    assert moved.read_bytes() == b"clip"
    assert not source.exists()


def test_place_file_leaves_blank_folder_alone(tmp_path):
    agent_path = ROOT / "host" / "agent.py"
    spec = importlib.util.spec_from_file_location("clipper_agent_blank", agent_path)
    agent = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(agent)
    source = tmp_path / "zoo.mp4"
    source.write_bytes(b"clip")
    assert agent.place_file(str(source), "") == str(source)
    assert source.exists()
