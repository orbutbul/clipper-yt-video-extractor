import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server


@pytest.fixture
def api():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        yield base
    finally:
        httpd.shutdown()
        httpd.server_close()


def get(url):
    with urlopen(url, timeout=3) as response:
        return response.status, json.loads(response.read().decode())


def post(url, payload):
    raw = json.dumps(payload).encode()
    request = Request(url, data=raw, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode())
    except HTTPError as error:
        return error.code, json.loads(error.read().decode())


def test_health(api):
    status, body = get(f"{api}/api/health")
    assert status == 200
    assert "yt_dlp" in body
    assert "ffmpeg" in body
    assert body["presets"]["mp4"].endswith("Clips")
    assert list(body["presets"]) == ["mp4"]


def test_shutdown_stops_server_process(api, monkeypatch):
    called = {}
    monkeypatch.setattr(server, "terminate_server", lambda: called.setdefault("hit", True))
    status, body = post(f"{api}/api/shutdown", {})
    assert status == 200
    assert body["ok"] is True
    assert called.get("hit") is True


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


def test_jobs_reject_empty_list(api):
    status, body = post(f"{api}/api/jobs", {"clips": []})
    assert status == 400
    assert "at least one clip" in body["error"].lower()


def test_jobs_reject_reversed_in_and_out(api, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True})
    status, body = post(
        f"{api}/api/jobs",
        {
            "clips": [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "parts": [{"name": "backwards", "start": "0:12", "end": "0:08"}],
            }]
        },
    )
    assert status == 400
    assert "before it starts" in body["error"]


def test_jobs_replace_stuck_busy(api, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True})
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
    status, body = post(
        f"{api}/api/jobs",
        {
            "clips": [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
            }]
        },
    )
    assert status == 200
    assert body["id"]
    assert server.jobs["oldjob"]["status"] == "error"
    assert "new clip" in server.jobs["oldjob"]["error"]


def test_jobs_reject_missing_ffmpeg(api, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": False, "ffprobe": True})
    status, body = post(
        f"{api}/api/jobs",
        {
            "clips": [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
            }]
        },
    )
    assert status == 400
    assert "ffmpeg" in body["error"]


def test_exists_reports_missing_file(api, tmp_path):
    status, body = post(
        f"{api}/api/exists",
        {"folder": str(tmp_path), "name": "missing", "format": "mp4"},
    )
    assert status == 200
    assert body["exists"] is False


def test_exists_reports_present_file(api, tmp_path):
    (tmp_path / "taken.mp4").write_bytes(b"x")
    status, body = post(
        f"{api}/api/exists",
        {"folder": str(tmp_path), "name": "taken", "format": "mp4"},
    )
    assert status == 200
    assert body["exists"] is True


def test_jobs_reject_duplicate_name(api, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True})
    (tmp_path / "taken.mp4").write_bytes(b"x")
    status, body = post(
        f"{api}/api/jobs",
        {
            "clips": [{
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "folder": str(tmp_path),
                "name_conflict": "stop",
                "parts": [{"name": "taken", "start": "0:00", "end": "+2"}],
            }]
        },
    )
    assert status == 409
    assert "already in the folder" in body["error"]


def test_jobs_reject_bad_url(api, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "tool_status", lambda: {"yt_dlp": True, "ffmpeg": True, "ffprobe": True})
    status, body = post(
        f"{api}/api/jobs",
        {"clips": [{"url": "not-a-link", "format": "mp4", "quality": "1080", "folder": str(tmp_path)}]},
    )
    assert status == 400
    assert "https://" in body["error"]
