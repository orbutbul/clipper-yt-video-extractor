import importlib.util
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_runtime():
    spec = importlib.util.spec_from_file_location("clipper_runtime", ROOT / "runtime.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_source_root_is_the_checkout():
    runtime = load_runtime()
    assert runtime.is_frozen() is False
    assert runtime.install_root() == ROOT
    assert runtime.clipper_argv("--host")[-2:] == [str(ROOT / "clipper.py"), "--host"]


def test_frozen_root_follows_the_binary(monkeypatch, tmp_path):
    runtime = load_runtime()
    binary = tmp_path / "Clipper"
    binary.write_text("", encoding="utf-8")
    monkeypatch.setattr(runtime.sys, "frozen", True, raising=False)
    monkeypatch.setattr(runtime.sys, "executable", str(binary))
    monkeypatch.delenv("CLIPPER_ROOT", raising=False)
    monkeypatch.setenv("CLIPPER_STATE", str(tmp_path / "state"))

    assert runtime.install_root() == tmp_path
    assert runtime.state_dir() == tmp_path / "state"
    assert runtime.clipper_argv("--job", "clip.json") == [str(binary), "--job", "clip.json"]


def native_roundtrip(payload: dict) -> dict:
    encoded = json.dumps(payload).encode("utf-8")
    result = subprocess.run(
        [sys.executable, "-u", str(ROOT / "clipper.py"), "--host"],
        input=struct.pack("<I", len(encoded)) + encoded,
        capture_output=True,
        timeout=8,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    length = struct.unpack("<I", result.stdout[:4])[0]
    return json.loads(result.stdout[4 : 4 + length].decode("utf-8"))


def test_clipper_host_mode_answers_ping():
    reply = native_roundtrip({"action": "ping"})
    assert reply["ok"] is True
    assert reply["ready"] is True


def test_clipper_job_mode_needs_a_job_file():
    result = subprocess.run(
        [sys.executable, "-u", str(ROOT / "clipper.py"), "--job"],
        capture_output=True,
        text=True,
        timeout=8,
    )
    assert result.returncode != 0
    assert "job file" in (result.stderr + result.stdout).lower()
