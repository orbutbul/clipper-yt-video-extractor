import importlib.util
import json
import os
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
AGENT_PATH = ROOT / "host" / "agent.py"


def load_agent(name: str):
    spec = importlib.util.spec_from_file_location(name, AGENT_PATH)
    agent = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(agent)
    return agent


TOKEN = "test-token"


def auth_headers(**extra):
    headers = {"X-Clipper-Token": TOKEN}
    headers.update(extra)
    return headers


def get(url: str, headers: dict | None = None):
    request = Request(url, headers=headers if headers is not None else auth_headers())
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode())
    except HTTPError as error:
        return error.code, json.loads(error.read().decode())


def post(url: str, payload: dict, headers: dict | None = None):
    raw = json.dumps(payload).encode()
    request = Request(
        url,
        data=raw,
        method="POST",
        headers=headers if headers is not None else auth_headers(**{"Content-Type": "application/json"}),
    )
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode())
    except HTTPError as error:
        return error.code, json.loads(error.read().decode())


@pytest.fixture
def agent_api(monkeypatch, tmp_path):
    agent = load_agent("clipper_agent_api")
    monkeypatch.setattr(agent, "API_TOKEN", TOKEN)
    monkeypatch.setattr(agent, "HOST_DIR", tmp_path)
    monkeypatch.setattr(agent.native, "JOB_FILE", tmp_path / "job.json")
    monkeypatch.setattr(agent, "pending", [])
    monkeypatch.setattr(agent, "current", None)
    monkeypatch.setattr(agent, "held_id", None)
    agent.pause_gate.set()
    # The queue is already marked running so a save does not start a download.
    monkeypatch.setattr(agent, "worker_started", True)
    monkeypatch.setattr(agent.server, "missing_tools_message", lambda: "")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        yield agent, base
    finally:
        httpd.shutdown()
        httpd.server_close()


def save_body(**extra):
    clip = {
        "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
        "format": "mp4",
        "quality": "1080",
        "folder": "",
        "videoTitle": "Me at the zoo",
        "parts": [{"name": "zoo", "start": "0:01", "end": "0:04"}],
    }
    clip.update(extra)
    return {"clip": clip}


def test_agent_health(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/health", headers={})
    assert status == 200
    assert body["ok"] is True


def test_agent_save_queues_the_clip(agent_api):
    agent, base = agent_api
    status, body = post(f"{base}/save", save_body())
    assert status == 200
    assert body["ok"] is True
    assert body["id"]
    assert body["queued"] == 1
    assert len(agent.pending) == 1
    assert agent.pending[0]["title"] == "Me at the zoo"
    assert agent.pending[0]["start"] == "0:01"
    assert agent.pending[0]["end"] == "0:04"
    assert agent.pending[0]["folder"] == ""


def test_agent_save_queues_a_second_clip(agent_api):
    agent, base = agent_api
    first = post(f"{base}/save", save_body())[1]
    second = post(f"{base}/save", save_body(videoTitle="Later", parts=[{"name": "later", "start": "0:01", "end": "0:04"}]))[1]
    assert first["id"] != second["id"]
    assert second["queued"] == 2
    assert [item["title"] for item in agent.pending] == ["Me at the zoo", "Later"]


def test_agent_save_rejects_missing_tools(agent_api, monkeypatch):
    agent, base = agent_api
    monkeypatch.setattr(
        agent.server,
        "missing_tools_message",
        lambda: "Clipper is missing ffmpeg and QuickJS. Reinstall Clipper, or put those tools in the tools folder.",
    )
    status, body = post(f"{base}/save", save_body())
    assert status == 200
    assert body["ok"] is False
    assert "QuickJS" in body["error"]
    assert agent.pending == []


def test_agent_save_rejects_empty_body(agent_api):
    _agent, base = agent_api
    status, body = post(f"{base}/save", {})
    assert status == 200
    assert body["ok"] is False
    assert "No clip" in body["error"]


def test_agent_save_rejects_missing_link(agent_api):
    agent, base = agent_api
    status, body = post(f"{base}/save", save_body(url=""))
    assert status == 200
    assert body["ok"] is False
    assert "link" in body["error"]
    assert agent.pending == []


def test_agent_save_holds_a_taken_name(agent_api, tmp_path):
    agent, base = agent_api
    (tmp_path / "zoo.webm").write_bytes(b"clip")
    status, body = post(f"{base}/save", save_body(folder=str(tmp_path)))
    assert status == 200
    assert body["ok"] is False
    assert body["code"] == "name_taken"
    assert body["id"]
    assert body["waiting"] is True
    assert "zoo.webm" in body["error"]
    assert len(agent.pending) == 1
    assert agent.pending[0]["waiting_name"] is True
    assert agent.pause_gate.is_set() is False


def test_agent_save_holds_a_name_already_in_the_queue(agent_api, tmp_path):
    agent, base = agent_api
    first = post(f"{base}/save", save_body(folder=str(tmp_path)))[1]
    status, body = post(f"{base}/save", save_body(folder=str(tmp_path), videoTitle="Again"))
    assert first["ok"] is True
    assert status == 200
    assert body["ok"] is False
    assert body["code"] == "name_taken"
    assert len(agent.pending) == 2
    assert agent.pause_gate.is_set() is False


def test_agent_save_resumes_after_a_new_name(agent_api, tmp_path):
    agent, base = agent_api
    (tmp_path / "zoo.mp4").write_bytes(b"clip")
    blocked = post(f"{base}/save", save_body(folder=str(tmp_path)))[1]
    status, body = post(f"{base}/save/name", {"id": blocked["id"], "name": "opening"})
    assert blocked["code"] == "name_taken"
    assert status == 200
    assert body["ok"] is True
    assert agent.pending[0]["name"] == "opening"
    assert agent.pending[0]["waiting_name"] is False
    assert agent.pause_gate.is_set() is True
    assert agent.held_id is None


def test_agent_save_keeps_waiting_when_the_new_name_is_taken(agent_api, tmp_path):
    agent, base = agent_api
    (tmp_path / "zoo.mp4").write_bytes(b"clip")
    (tmp_path / "opening.mkv").write_bytes(b"clip")
    blocked = post(f"{base}/save", save_body(folder=str(tmp_path)))[1]
    status, body = post(f"{base}/save/name", {"id": blocked["id"], "name": "opening"})
    assert status == 200
    assert body["ok"] is False
    assert body["code"] == "name_taken"
    assert agent.pause_gate.is_set() is False
    assert agent.pending[0]["name"] == "opening"


def test_agent_save_cancel_drops_the_waiting_job(agent_api, tmp_path):
    agent, base = agent_api
    (tmp_path / "zoo.mp4").write_bytes(b"clip")
    blocked = post(f"{base}/save", save_body(folder=str(tmp_path)))[1]
    status, body = post(f"{base}/save/cancel", {"id": blocked["id"]})
    assert status == 200
    assert body["ok"] is True
    assert agent.pending == []
    assert agent.pause_gate.is_set() is True


def test_agent_save_accepts_mp3(agent_api):
    agent, base = agent_api
    status, body = post(f"{base}/save", save_body(format="mp3", quality="best"))
    assert status == 200
    assert body["ok"] is True
    assert body["id"]
    assert agent.pending[0]["payload"][0]["format"] == "mp3"


def test_agent_save_rejects_missing_marks(agent_api):
    agent, base = agent_api
    status, body = post(f"{base}/save", save_body(parts=[{"name": "zoo", "start": "0:01", "end": ""}]))
    assert status == 200
    assert body["ok"] is False
    assert "mark" in body["error"]
    assert agent.pending == []


def test_agent_save_rejects_bad_json(agent_api):
    _agent, base = agent_api
    request = Request(
        f"{base}/save",
        data=b"{",
        method="POST",
        headers=auth_headers(**{"Content-Type": "application/json"}),
    )
    try:
        with urlopen(request, timeout=3) as response:
            status, body = response.status, json.loads(response.read().decode())
    except HTTPError as error:
        status, body = error.code, json.loads(error.read().decode())
    assert status == 400
    assert body["ok"] is False


def test_agent_job_missing(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/job?id=missing")
    assert status == 404
    assert body["ok"] is False


def test_agent_unknown_path(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/nope")
    assert status == 404
    assert body["ok"] is False


def test_history_file_is_created_when_missing(tmp_path, monkeypatch):
    agent = load_agent("clipper_agent_history")
    history_file = tmp_path / "history.json"
    monkeypatch.setattr(agent, "HISTORY_FILE", history_file)
    monkeypatch.setattr(agent, "history", None)

    loaded = agent.load_history()

    assert loaded == []
    assert history_file.is_file()
    assert json.loads(history_file.read_text(encoding="utf-8")) == []
    agent.history = [{"id": "saved1", "name": "zoo"}]
    agent.save_history()
    assert json.loads(history_file.read_text(encoding="utf-8"))[0]["name"] == "zoo"


def test_window_state_includes_browser_choices(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/window")
    assert status == 200
    assert body["browser"]["chosen"]
    assert isinstance(body["browser"]["browsers"], list)


def test_window_can_choose_a_browser(agent_api, monkeypatch):
    agent, base = agent_api
    monkeypatch.setattr(
        agent.browser_setup,
        "choose_browser",
        lambda browser: {"ok": True, "chosen": browser, "hint": "ready", "browsers": []},
    )
    status, body = post(f"{base}/window/browser", {"browser": "edge"})
    assert status == 200
    assert body["ok"] is True
    assert body["chosen"] == "edge"


def test_window_state_shows_history(agent_api):
    agent, base = agent_api
    agent.history = [
        {
            "id": "saved1",
            "name": "zoo",
            "title": "Me at the zoo",
            "start": "0:01",
            "end": "0:04",
            "folder": "",
            "path": "clips/zoo.mp4",
        }
    ]
    status, body = get(f"{base}/window")
    assert status == 200
    assert body["ok"] is True
    assert body["status"] == "Saved"
    assert body["clip"]["name"] == "zoo"
    assert body["history"][0]["title"] == "Me at the zoo"
    assert "tools" in body
    assert "tools_error" in body


def test_window_rename_updates_a_queued_clip(agent_api):
    agent, base = agent_api
    saved = post(f"{base}/save", save_body())[1]
    status, body = post(f"{base}/window/rename", {"id": saved["id"], "name": "opening"})
    assert status == 200
    assert body["ok"] is True
    assert agent.pending[0]["name"] == "opening"
    assert agent.pending[0]["payload"][0]["parts"][0]["name"] == "opening"


def test_cancelled_folder_pick_returns_nothing(monkeypatch):
    agent = load_agent("clipper_agent_pick")

    class FakeWindow:
        def create_file_dialog(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr(agent, "ui_window", FakeWindow())
    assert agent.pick_folder_for("saved1", "") == ""


def test_save_requires_the_local_token(agent_api):
    _agent, base = agent_api
    status, body = post(f"{base}/save", save_body(), headers={"Content-Type": "application/json"})
    assert status == 401
    assert body["ok"] is False
    assert agent_api[0].pending == []


def test_save_rejects_a_website_origin(agent_api):
    _agent, base = agent_api
    status, body = post(
        f"{base}/save",
        save_body(),
        headers=auth_headers(**{"Content-Type": "application/json", "Origin": "https://evil.example"}),
    )
    assert status == 403
    assert body["ok"] is False


def test_save_rejects_plain_text(agent_api):
    _agent, base = agent_api
    status, body = post(
        f"{base}/save",
        save_body(),
        headers=auth_headers(**{"Content-Type": "text/plain"}),
    )
    assert status == 415
    assert body["ok"] is False


def test_health_rejects_a_website_origin(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/health", headers={"Origin": "https://evil.example"})
    assert status == 403
    assert body["ok"] is False


def test_extension_origin_gets_cors_headers(agent_api):
    _agent, base = agent_api
    request = Request(
        f"{base}/save",
        method="OPTIONS",
        headers={
            "Origin": "chrome-extension://kgekmmpoccjojaimikdjbamifdgdjfph",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-clipper-token",
        },
    )
    with urlopen(request, timeout=3) as response:
        assert response.status == 204
        assert response.headers["Access-Control-Allow-Origin"] == "chrome-extension://kgekmmpoccjojaimikdjbamifdgdjfph"
        assert "X-Clipper-Token" in response.headers["Access-Control-Allow-Headers"]


def test_window_accepts_the_local_cookie(agent_api):
    _agent, base = agent_api
    status, body = get(f"{base}/window", headers={"Cookie": f"clipper_token={TOKEN}"})
    assert status == 200
    assert body["ok"] is True


def test_window_open_refuses_an_unknown_folder(agent_api, monkeypatch):
    if os.name != "nt":
        pytest.skip("this unknown-folder path is a Windows path")
    agent, base = agent_api
    opened = []
    monkeypatch.setattr(agent.subprocess, "Popen", lambda *args, **kwargs: opened.append(args))
    status, body = post(f"{base}/window/open", {"path": r"C:\Windows\System32"})
    assert status == 403
    assert body["ok"] is False
    assert opened == []


def test_window_open_allows_a_clip_folder(agent_api, monkeypatch, tmp_path):
    agent, base = agent_api
    clip = tmp_path / "clips"
    clip.mkdir()
    monkeypatch.setattr(agent.server, "CLIP_DIR", clip)
    opened = []
    monkeypatch.setattr(agent.subprocess, "Popen", lambda *args, **kwargs: opened.append(args))
    status, body = post(f"{base}/window/open", {"path": str(clip)})
    assert status == 200
    assert body["ok"] is True
    assert opened


def test_stage_progress_marks_saved_and_downloading():
    agent = load_agent("clipper_agent_progress")
    done = {"id": "a", "busy": False, "done": True}
    assert agent.stage_progress({"ok": True, "id": "a", "status": "done", "clips": [{"state": "done"}]}, done, 1)[0] == 100.0
    busy = {"id": "a", "busy": True}
    job = {"ok": True, "id": "a", "status": "running", "progress": 50, "clips": [{"state": "downloading", "message": "Downloading"}]}
    percent, label = agent.stage_progress(job, busy, 1)
    assert percent == 55.0
    assert label == "Downloading"
