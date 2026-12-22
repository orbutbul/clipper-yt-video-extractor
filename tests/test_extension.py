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


def test_settings_quality_options_include_mp4_and_mp3():
    assert eval_js("Object.keys(CLIPPER_QUALITY)") == ["mp4", "mp3"]
    assert eval_js("defaultQuality('mp4')") == "best"
    assert eval_js("defaultQuality('mp3')") == "best"
    assert eval_js("CLIPPER_QUALITY.mp4[0][0]") == "best"
    assert eval_js("CLIPPER_FORMAT_LABELS.mp4") == "MP4 video"
    assert eval_js("CLIPPER_FORMAT_LABELS.mp3") == "MP3 audio"
    assert eval_js("clipSaveChoices()[0]") == ["mp4:best", "MP4 video, best quality"]
    assert eval_js("clipSaveChoices().map((row) => row[0])") == [
        "mp4:best",
        "mp4:1080",
        "mp4:720",
        "mp4:480",
        "mp3:best",
        "mp3:320",
        "mp3:192",
        "mp3:128",
    ]
    assert eval_js('parseClipChoice("mp3:192")') == {"format": "mp3", "quality": "192"}


def test_download_mode_labels():
    assert eval_js("CLIPPER_DOWNLOAD_MODES.map((row) => row[0])") == ["auto", "native", "hls"]
    assert eval_js('downloadModeLabel("auto")') == "Auto"
    assert eval_js('downloadModeLabel("native")') == "Full video"


def test_blank_folder_stays_blank():
    assert eval_js('clipSaveFolder("")') == ""
    assert eval_js('clipSaveFolder("   ")') == ""
    assert eval_js('clipSaveFolder("C:\\\\Users\\\\Or\\\\Downloads\\\\Clips")') == ""
    assert eval_js('clipSaveFolder("../clips/")') == ""
    assert eval_js('clipSaveFolder("D:\\\\Clips")') == "D:\\Clips"
    assert eval_js('clipDisplayFolder("")') == "../clips/"


def test_blank_folder_uses_project_default():
    assert eval_js('clipFolderPath("", "C:\\\\proj\\\\clips")') == "C:\\proj\\clips"
    assert eval_js('clipFolderPath("D:\\\\Clips", "C:\\\\proj\\\\clips")') == "D:\\Clips"
    assert eval_js('clipFolderPath("../clips/", "../clips/")') == ""


def test_mark_keys_default_and_reject_duplicates():
    assert eval_js("clipMarkKeys({})") == {"inKey": "i", "outKey": "o"}
    assert eval_js('clipMarkKeys({"markInKey": "A", "markOutKey": "s"})') == {"inKey": "a", "outKey": "s"}
    assert eval_js('clipMarkKeys({"markInKey": "x", "markOutKey": "x"})') == {"inKey": "x", "outKey": ""}
    assert eval_js('clipMarkKeys({"markInKey": "", "markOutKey": "o"})') == {"inKey": "", "outKey": "o"}
    assert eval_js('clipMarkKeys({"markInKey": "Ctrl+Shift+I", "markOutKey": "alt+o"})') == {
        "inKey": "ctrl+shift+i",
        "outKey": "alt+o",
    }
    assert eval_js('clipKeyLabel("a")') == "A"
    assert eval_js('clipKeyLabel("ctrl+shift+i")') == "Ctrl+Shift+I"
    assert eval_js('clipKeyLabel("")') == "None"
    assert eval_js('clipChordFromEvent({key: "I", ctrlKey: true, altKey: false, shiftKey: true, metaKey: false})') == "ctrl+shift+i"
    assert eval_js('clipEventMatchesChord({key: "i", ctrlKey: false, altKey: false, shiftKey: false, metaKey: false}, "i")') is True
    assert eval_js('clipEventMatchesChord({key: "i", ctrlKey: true, altKey: false, shiftKey: false, metaKey: false}, "i")') is False


FIREFOX_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:128.0) Gecko/20100101 Firefox/128.0"
CHROME_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
EDGE_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
OPERA_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 OPR/116.0.0.0"


def test_reload_hint_names_the_running_browser():
    assert eval_js(f'clipperBrowserName({FIREFOX_UA!r})') == "Firefox"
    assert eval_js(f'clipperBrowserName({CHROME_UA!r})') == "Chrome"
    assert eval_js(f'clipperBrowserName({EDGE_UA!r})') == "Edge"
    assert eval_js(f'clipperBrowserName({OPERA_UA!r})') == "Opera"
    assert eval_js(f'clipperExtensionsPage({FIREFOX_UA!r})') == "about:debugging"
    assert eval_js(f'clipperExtensionsPage({CHROME_UA!r})') == "chrome://extensions"
    assert eval_js(f'clipperExtensionsPage({EDGE_UA!r})') == "edge://extensions"
    assert eval_js(f'clipperExtensionsPage({OPERA_UA!r})') == "opera://extensions"
    assert "Firefox" in eval_js(f'clipperReloadHint({FIREFOX_UA!r})')
    assert "about:debugging" in eval_js(f'clipperReloadHint({FIREFOX_UA!r})')
    assert "Chrome" in eval_js(f'clipperReloadHint({CHROME_UA!r})')
    assert "chrome://extensions" in eval_js(f'clipperReloadHint({CHROME_UA!r})')
    assert "Edge" in eval_js(f'clipperReloadHint({EDGE_UA!r})')
    assert "edge://extensions" in eval_js(f'clipperReloadHint({EDGE_UA!r})')
    assert "Firefox" not in eval_js(f'clipperReloadHint({CHROME_UA!r})')
    assert "about:debugging" not in eval_js(f'clipperReloadHint({CHROME_UA!r})')


def test_format_time_marks():
    assert eval_js("formatTime(4)") == "0:04"
    assert eval_js("formatTime(65.4)") == "1:05.4"
    assert eval_js("formatTime(3723)") == "1:02:03"
    assert eval_js("formatTime(null)") == ""
