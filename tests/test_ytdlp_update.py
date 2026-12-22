import hashlib
from pathlib import Path

import pytest
from conftest import tool_filename

import server


@pytest.fixture(autouse=True)
def isolate_ytdlp_state(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "user_tools_dir", lambda: tmp_path / "user-tools")
    monkeypatch.setattr(server, "TOOLS_DIR", tmp_path / "bundled-tools")
    (tmp_path / "bundled-tools").mkdir()
    server.set_ytdlp_state(
        current="",
        latest="",
        available=False,
        checking=False,
        updating=False,
        message="",
    )
    monkeypatch.setattr(server, "download_busy", lambda: False)
    yield
    server.set_ytdlp_state(
        current="",
        latest="",
        available=False,
        checking=False,
        updating=False,
        message="",
    )


def test_user_yt_dlp_is_preferred_over_the_bundled_copy(tmp_path):
    name = tool_filename("yt-dlp")
    bundled = tmp_path / "bundled-tools" / name
    updated = tmp_path / "user-tools" / name
    bundled.write_bytes(b"bundled")
    updated.parent.mkdir()
    updated.write_bytes(b"updated")
    assert server.tool_file("yt-dlp") == updated
    assert server.yt_dlp_bin() == [str(updated)]


def test_newer_version_compares_yt_dlp_dates():
    assert server.newer_version("2026.12.20", "2026.12.12")
    assert not server.newer_version("2026.12.12", "2026.12.12")
    assert not server.newer_version("2026.12.12", "2026.12.20")


def test_quiet_check_marks_a_newer_release(monkeypatch):
    monkeypatch.setattr(server, "yt_dlp_version", lambda: "2026.12.12")
    monkeypatch.setattr(
        server,
        "latest_ytdlp_release",
        lambda: {
            "version": "2026.12.20",
            "exe_url": f"https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.20/{server.ytdlp_release_asset()}",
            "sums_url": "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.20/SHA2-256SUMS",
        },
    )
    state = server.check_yt_dlp_update()
    assert state["available"] is True
    assert state["latest"] == "2026.12.20"
    assert "2026.12.20" in state["message"]


def test_update_refuses_during_a_save(monkeypatch):
    monkeypatch.setattr(server, "download_busy", lambda: True)
    state = server.start_yt_dlp_update()
    assert state["updating"] is False
    assert "current save" in state["message"]


def test_update_writes_the_user_copy(tmp_path, monkeypatch):
    payload = b"fake-yt-dlp"
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(server, "yt_dlp_version", lambda: "2026.12.12")
    monkeypatch.setattr(
        server,
        "latest_ytdlp_release",
        lambda: {
            "version": "2026.12.20",
            "exe_url": f"https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.20/{server.ytdlp_release_asset()}",
            "sums_url": "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.20/SHA2-256SUMS",
        },
    )

    def fake_read(url: str, timeout: float = 20) -> bytes:
        if url.endswith("SHA2-256SUMS"):
            return f"{digest}  {server.ytdlp_release_asset()}\n".encode()
        return payload

    class Result:
        returncode = 0
        stdout = "2026.12.20\n"

    monkeypatch.setattr(server, "read_url", fake_read)
    monkeypatch.setattr(server.subprocess, "run", lambda *args, **kwargs: Result())
    state = server.update_yt_dlp()
    written = Path(server.user_tools_dir()) / tool_filename("yt-dlp")
    assert written.read_bytes() == payload
    assert state["current"] == "2026.12.20"
    assert state["available"] is False
    assert state["updating"] is False
