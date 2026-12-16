from pathlib import Path

import pytest

import server


def test_clean_entry_blank_times_are_whole_video(tmp_path):
    clips = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mp4",
            "quality": "480",
            "folder": str(tmp_path),
            "name": "whole",
            "start": "",
            "end": "",
        },
        0,
    )
    assert clips[0]["start"] is None
    assert clips[0]["end"] is None


def test_clean_entry_rejects_unknown_format(tmp_path):
    with pytest.raises(ValueError, match="mp4, mov, mp3, or wav"):
        server.clean_entry(
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "avi",
                "quality": "480",
                "folder": str(tmp_path),
            },
            0,
        )


def test_clean_entry_accepts_mov_and_wav(tmp_path):
    mov = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mov",
            "quality": "720",
            "folder": str(tmp_path),
        },
        0,
    )
    wav = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "wav",
            "quality": "48000",
            "folder": str(tmp_path),
        },
        0,
    )
    assert mov[0]["format"] == "mov"
    assert wav[0]["format"] == "wav"


def test_clean_entry_rejects_unknown_quality(tmp_path):
    with pytest.raises(ValueError, match="quality"):
        server.clean_entry(
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "144",
                "folder": str(tmp_path),
            },
            0,
        )


def test_resolve_folder_strips_quotes(tmp_path):
    quoted = f'"{tmp_path}"'
    assert server.resolve_folder(quoted) == Path(tmp_path).resolve()


def test_two_parts_keep_numeric_source_duration(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    monkeypatch.setattr(server, "download_source", lambda *_args, **_kwargs: source)
    monkeypatch.setattr(server, "probe_seconds", lambda _path: 19.0)
    monkeypatch.setattr(server, "export_clip", lambda *_args, **_kwargs: tmp_path / "a.mp4")
    monkeypatch.setattr(server, "duration_of", lambda _path: "0:04")
    (tmp_path / "a.mp4").write_bytes(b"x" * 8)
    job = {
        "id": "two-parts",
        "status": "running",
        "error": "",
        "clips": [
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "start": 0.0,
                "end": 4.0,
                "folder": str(tmp_path),
                "name": "one",
                "state": "queued",
                "message": "Waiting",
                "path": "",
            },
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "start": 8.0,
                "end": 12.0,
                "folder": str(tmp_path),
                "name": "two",
                "state": "queued",
                "message": "Waiting",
                "path": "",
            },
        ],
        "log": [],
    }
    with server.lock:
        server.busy = True
    server.run_job(job)
    assert [clip["state"] for clip in job["clips"]] == ["done", "done"]


def test_apply_padding_extends_span():
    start, end = server.apply_padding(10.0, 20.0, 2.0, 3.0)
    assert start == 8.0
    assert end == 23.0


def test_apply_padding_does_not_go_before_zero():
    start, end = server.apply_padding(1.0, 5.0, 4.0, 1.0)
    assert start == 0.0
    assert end == 6.0


def test_clamp_span_caps_end():
    start, end = server.clamp_span(0.0, 40.0, 19.0)
    assert start == 0.0
    assert end == 19.0


def test_log_has_403():
    assert server.log_has_403({"log": ["ERROR: unable to download video data: HTTP Error 403: Forbidden"]})
    assert not server.log_has_403({"log": ["[download] 100%"]})


def test_parse_download_percent():
    assert server.parse_download_percent("[download]  45.2% of 10MiB") == 45.2
    assert server.parse_download_percent("Saved clip.mp4") is None


def test_clean_entry_applies_padding(tmp_path):
    clips = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mp4",
            "quality": "480",
            "folder": str(tmp_path),
            "pad_before": 1,
            "pad_after": 2,
            "name": "padded",
            "start": "0:10",
            "end": "0:15",
        },
        0,
    )
    assert clips[0]["mark_start"] == 10
    assert clips[0]["mark_end"] == 15
    assert clips[0]["start"] == 9
    assert clips[0]["end"] == 17


def test_download_drop_marks_error(monkeypatch, tmp_path):
    def boom(*_args, **_kwargs):
        raise RuntimeError("network dropped")

    monkeypatch.setattr(server, "download_source", boom)
    job = {
        "id": "drop-test",
        "status": "running",
        "error": "",
        "clips": [
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "mp4",
                "quality": "480",
                "start": 0.0,
                "end": 3.0,
                "folder": str(tmp_path),
                "name": "drop",
                "state": "queued",
                "message": "Waiting",
                "path": "",
            }
        ],
        "log": [],
    }
    with server.lock:
        server.busy = True
    server.run_job(job)
    assert job["clips"][0]["state"] == "error"
    assert "network dropped" in job["clips"][0]["message"]
    assert not list(tmp_path.iterdir())
