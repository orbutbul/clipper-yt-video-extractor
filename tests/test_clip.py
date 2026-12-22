from pathlib import Path

import pytest

import server


def test_blank_folder_uses_project_clips():
    clips = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mp4",
            "quality": "480",
            "folder": "",
            "name": "whole",
            "start": "0:01",
            "end": "0:04",
        },
        0,
    )
    assert Path(clips[0]["folder"]) == server.CLIP_DIR.resolve()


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
    with pytest.raises(ValueError, match="must be mp4 or mp3"):
        server.clean_entry(
            {
                "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                "format": "avi",
                "quality": "480",
                "folder": str(tmp_path),
            },
            0,
        )


def test_clean_entry_accepts_mp3(tmp_path):
    clips = server.clean_entry(
        {
            "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "format": "mp3",
            "quality": "best",
            "folder": str(tmp_path),
            "name": "zoo",
            "start": "0:01",
            "end": "0:04",
        },
        0,
    )
    assert clips[0]["format"] == "mp3"
    assert clips[0]["quality"] == "best"


def test_clean_entry_rejects_converted_formats(tmp_path):
    for kind in ("mov", "wav"):
        with pytest.raises(ValueError, match="must be mp4 or mp3"):
            server.clean_entry(
                {
                    "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
                    "format": kind,
                    "quality": "480",
                    "folder": str(tmp_path),
                },
                0,
            )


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


def test_choose_download_auto_short_video_is_native():
    window = (30.0, 40.0)
    assert server.choose_download_method("auto", window, 136.0) == "native"


def test_choose_download_auto_long_video_short_clip_is_hls():
    window = (900.0, 910.0)
    assert server.choose_download_method("auto", window, 2926.0) == "hls"


def test_choose_download_auto_long_video_long_clip_is_native():
    window = (0.0, 120.0)
    assert server.choose_download_method("auto", window, 2926.0) == "native"


def test_choose_download_native_never_hls():
    window = (900.0, 910.0)
    assert server.choose_download_method("native", window, 2926.0) == "native"


def test_choose_download_hls_forced():
    window = (30.0, 40.0)
    assert server.choose_download_method("hls", window, 136.0) == "hls"


def test_choose_download_missing_duration_is_native():
    assert server.choose_download_method("auto", (30.0, 33.0), None) == "native"


def test_download_arg_sets_hls_includes_sections_then_native():
    clips = [{"start": 10.0, "end": 20.0}]
    sets = server.download_arg_sets("1080", "hls", clips)
    assert sets[0][0] == "-f"
    assert "-S" in sets[0] and "proto:m3u8" in sets[0]
    assert "--download-sections" in sets[0]
    assert "-S" not in sets[2]


def test_clean_entry_defaults_download_mode_auto(tmp_path):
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
    assert clips[0]["download_mode"] == "auto"


def test_download_range_covers_marked_span():
    args = server.download_range([{"start": 10.0, "end": 20.0}])
    assert args[0] == "--download-sections"
    assert args[1] == "*8.000-22.000"


def test_download_range_whole_video_when_unmarked():
    assert server.download_range([{"start": None, "end": None}]) == []


def test_section_origin_full_file_keeps_original_times():
    window = (8.0, 22.0)
    assert server.section_origin(window, 600.0) == 0.0
    assert server.section_origin(window, 14.0) == 8.0


def test_log_has_403():
    assert server.log_has_403({"log": ["ERROR: unable to download video data: HTTP Error 403: Forbidden"]})
    assert not server.log_has_403({"log": ["[download] 100%"]})


def test_parse_download_percent():
    assert server.parse_download_percent("[download]  45.2% of 10MiB") == 45.2
    assert server.parse_download_percent("Saved clip.mp4") is None


def test_parse_ffmpeg_seconds():
    assert server.parse_ffmpeg_seconds("frame= 10 time=00:00:04.20 bitrate=100kbits/s") == 4.2
    assert abs(server.parse_ffmpeg_seconds("out_time_us=2500000") - 2.5) < 0.001
    assert server.parse_ffmpeg_seconds("Saved clip.mp4") is None


def test_parse_ffmpeg_duration():
    assert server.parse_ffmpeg_duration("Duration: 00:00:12.34, start: 0.000000, bitrate: 128 kb/s") == 12.34
    assert server.parse_ffmpeg_duration("Duration: 01:02:03.50, start: 0.000000, bitrate: 800 kb/s") == 3723.5
    assert server.parse_ffmpeg_duration("Duration: N/A, bitrate: N/A") is None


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


def test_listed_processes_returns_list():
    rows = server.listed_processes()
    assert isinstance(rows, list)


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
