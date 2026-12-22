import pytest

import server


def test_tool_status_names_the_download_tools():
    body = server.tool_status()
    assert "yt_dlp" in body
    assert "ffmpeg" in body
    assert "ffprobe" in body
    assert "js_runtime" in body
    assert str(server.PRESETS["mp4"]).replace("\\", "/").endswith("/clips")
    assert list(server.PRESETS) == ["mp4", "mp3"]


def test_bundled_tools_are_preferred(tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    ffmpeg = tools / ("ffmpeg.exe" if server.os.name == "nt" else "ffmpeg")
    qjs = tools / ("qjs.exe" if server.os.name == "nt" else "qjs")
    yt_dlp = tools / ("yt-dlp.exe" if server.os.name == "nt" else "yt-dlp")
    ffmpeg.write_bytes(b"")
    qjs.write_bytes(b"")
    yt_dlp.write_bytes(b"")
    monkeypatch.setattr(server, "TOOLS_DIR", tools)
    monkeypatch.setattr(server, "user_tools_dir", lambda: tmp_path / "user-tools")
    assert server.tool_exe("ffmpeg") == str(ffmpeg)
    assert server.yt_dlp_bin() == [str(yt_dlp)]
    assert server.js_runtime_args() == ["--js-runtimes", f"quickjs:{qjs}"]
    assert server.js_runtime_ready() is True


def test_node_is_only_a_js_runtime_fallback(tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    node = tools / ("node.exe" if server.os.name == "nt" else "node")
    node.write_bytes(b"")
    monkeypatch.setattr(server, "TOOLS_DIR", tools)
    monkeypatch.setattr(server, "user_tools_dir", lambda: tmp_path / "user-tools")
    monkeypatch.setattr(server.shutil, "which", lambda _name: None)
    assert server.js_runtime_args() == ["--js-runtimes", f"node:{node}"]
    assert server.tool_status()["js_runtime"] is True


def test_missing_tools_are_named_for_the_window(monkeypatch):
    monkeypatch.setattr(
        server,
        "tool_status",
        lambda: {"yt_dlp": True, "ffmpeg": False, "ffprobe": False, "js_runtime": False},
    )
    assert server.missing_tool_names() == ["ffmpeg", "ffprobe", "QuickJS"]
    assert "ffmpeg, ffprobe, and QuickJS" in server.missing_tools_message()


def test_terminate_server_stops_download_first(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "stop_active_process", lambda: calls.append("stop"))
    monkeypatch.setattr(server, "kill_stray_downloads", lambda: calls.append("stray"))

    class FakeThread:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            calls.append("exit")

    monkeypatch.setattr(server.threading, "Thread", FakeThread)
    with server.lock:
        server.busy = True
        server.current_job_id = "job1"
        server.jobs["job1"] = {
            "id": "job1",
            "status": "running",
            "error": "",
            "progress_text": "Downloading",
            "clips": [{"state": "downloading", "message": "Downloading the video"}],
        }
    server.terminate_server()
    assert calls[:2] == ["stop", "stray"]
    assert server.jobs["job1"]["status"] == "error"
    assert server.busy is False


def test_jobs_reject_empty_list(monkeypatch):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True, "js_runtime": True})
    with pytest.raises(ValueError, match="at least one clip"):
        server.clips_from_payload([])


def test_jobs_reject_reversed_in_and_out(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True, "js_runtime": True})
    with pytest.raises(ValueError, match="before it starts"):
        server.clips_from_payload(
            [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "parts": [{"name": "backwards", "start": "0:12", "end": "0:08"}],
            }]
        )


def test_jobs_replace_stuck_busy(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True, "js_runtime": True})
    monkeypatch.setattr(server, "run_job", lambda _job: None)
    with server.lock:
        server.busy = True
        server.current_job_id = "oldjob"
        server.jobs["oldjob"] = {
            "id": "oldjob",
            "status": "running",
            "error": "",
            "clips": [{"state": "downloading", "message": "Downloading the video", "name": "old", "path": ""}],
            "log": [],
        }
    clips = server.clips_from_payload(
        [{
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mp4",
            "quality": "480",
            "folder": str(tmp_path),
        }]
    )
    job = server.make_job(clips)
    server.begin_job(job)
    assert job["id"]
    assert server.jobs["oldjob"]["status"] == "error"
    assert "new clip" in server.jobs["oldjob"]["error"]


def test_jobs_reject_missing_ffmpeg(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": False, "ffprobe": True, "js_runtime": True})
    with pytest.raises(ValueError, match="ffmpeg"):
        server.clips_from_payload(
            [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
            }]
        )


def test_exists_reports_missing_file(tmp_path):
    folder = server.resolve_folder(str(tmp_path))
    path_on_disk = server.destination_for(folder, "missing", "mp4")
    assert path_on_disk.exists() is False


def test_exists_reports_present_file(tmp_path):
    (tmp_path / "taken.mp4").write_bytes(b"x")
    folder = server.resolve_folder(str(tmp_path))
    path_on_disk = server.destination_for(folder, "taken", "mp4")
    assert path_on_disk.exists() is True


def test_jobs_reject_duplicate_name(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True, "js_runtime": True})
    (tmp_path / "taken.mp4").write_bytes(b"x")
    with pytest.raises(server.NameTaken, match="already in the folder"):
        server.clips_from_payload(
            [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "name_conflict": "stop",
                "parts": [{"name": "taken", "start": "0:00", "end": "+2"}],
            }]
        )


def test_jobs_reject_bad_url(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True, "js_runtime": True})
    with pytest.raises(ValueError, match="https://"):
        server.clips_from_payload(
            [{"url": "not-a-link", "format": "mp4", "quality": "1080", "folder": str(tmp_path)}]
        )
