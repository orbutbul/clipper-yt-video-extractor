import json
import shutil
import subprocess
from pathlib import Path

import pytest

LOGIC = Path(__file__).resolve().parents[1] / "extension" / "clip-logic.js"


def eval_js(expression: str):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = LOGIC.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({expression}))\n"
    result = subprocess.run(
        [node, "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_hover_time_beats_playhead():
    assert eval_js("chosenMarkTime({over: true, time: 12.4}, 3)") == 12.4


def test_playhead_used_off_timeline():
    assert eval_js("chosenMarkTime({over: false, time: 12.4}, 3)") == 3


def test_playhead_when_hover_time_missing():
    assert eval_js("chosenMarkTime({over: true, time: null}, 8)") == 8


def test_save_disabled_when_in_equals_out():
    assert eval_js("clipSaveAllowed(4, 4)") is False


def test_save_disabled_when_out_before_in():
    assert eval_js("clipSaveAllowed(12, 8)") is False


def test_save_enabled_when_out_after_in():
    assert eval_js("clipSaveAllowed(8, 12)") is True


def test_save_disabled_when_a_mark_is_missing():
    assert eval_js("clipSaveAllowed(5, null)") is False
    assert eval_js("clipSaveAllowed(null, 5)") is False


def test_shorts_url_video_id():
    assert eval_js('youtubeVideoId("https://www.youtube.com/shorts/jNQXAC9IVRw")') == "jNQXAC9IVRw"


def test_watch_url_video_id():
    assert eval_js('youtubeVideoId("https://www.youtube.com/watch?v=jNQXAC9IVRw")') == "jNQXAC9IVRw"


def test_share_and_live_video_ids():
    assert eval_js('youtubeVideoId("https://youtu.be/jNQXAC9IVRw")') == "jNQXAC9IVRw"
    assert eval_js('youtubeVideoId("https://www.youtube.com/live/jNQXAC9IVRw")') == "jNQXAC9IVRw"
    assert eval_js('youtubeVideoId("https://www.youtube.com/embed/jNQXAC9IVRw")') == "jNQXAC9IVRw"
    assert eval_js('isYouTubeUrl("https://music.youtube.com/watch?v=jNQXAC9IVRw")') is True


def test_apply_padding_js():
    assert eval_js("applyPadding(10, 20, 2, 3)") == {"start": 8, "end": 23}


def test_settings_quality_options_are_native_mp4():
    assert eval_js("Object.keys(CLIPPER_QUALITY)") == ["mp4"]
    assert eval_js("defaultQuality('mp4')") == "1080"


def test_download_mode_labels():
    assert eval_js("CLIPPER_DOWNLOAD_MODES.map((row) => row[0])") == ["auto", "native", "hls"]
    assert eval_js('downloadModeLabel("auto")') == "Auto"
    assert eval_js('downloadModeLabel("native")') == "Full video"
