import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOGIC = ROOT / "extension" / "clip-logic.js"
MANIFEST = ROOT / "extension" / "manifest.json"
CHROME_EXTENSION_ID = "kgekmmpoccjojaimikdjbamifdgdjfph"


def chrome_extension_id(public_key: str) -> str:
    digest = hashlib.sha256(base64.b64decode(public_key)).hexdigest()[:32]
    return "".join(chr(ord("a") + int(digit, 16)) for digit in digest)


def eval_js(expression: str):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = LOGIC.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({expression}))\n"
    # clip-logic.js is passed to Node as a file. node -e puts the whole script on
    # the Windows command line, and that broke after the file grew past 8 KB.
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as handle:
        handle.write(script)
        script_path = handle.name
    try:
        result = subprocess.run(
            [node, script_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        Path(script_path).unlink(missing_ok=True)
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


def test_manifest_supports_firefox_and_chrome():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert manifest["browser_specific_settings"]["gecko"]["id"] == "clipper@localhost"
    assert manifest["minimum_chrome_version"] == "121"
    assert manifest["background"]["scripts"] == ["clip-logic.js", "background.js"]
    assert manifest["background"]["service_worker"] == "background.js"
    assert "nativeMessaging" in manifest["permissions"]
    assert chrome_extension_id(manifest["key"]) == CHROME_EXTENSION_ID


def test_pack_extension_writes_an_unsigned_xpi(tmp_path, monkeypatch):
    import importlib.util
    import zipfile

    spec = importlib.util.spec_from_file_location(
        "clipper_pack_extension",
        ROOT / "scripts" / "pack-extension.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    output = tmp_path / "clipper.xpi"
    monkeypatch.setattr(module, "OUTPUT", output)

    packed = module.pack()

    assert packed == output
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
    assert "manifest.json" in names
    assert "background.js" in names
    assert "theme.js" not in names


def test_save_waits_for_the_token_before_the_timeout():
    text = (ROOT / "extension" / "background.js").read_text(encoding="utf-8")
    token_at = text.index('headers["X-Clipper-Token"] = await loadAgentToken()')
    timer_at = text.index("setTimeout(() => controller.abort(), timeoutMs)")
    assert token_at < timer_at
    assert "}, 15000);" in text
    assert "}, 2000);" not in text


def test_extension_copy_is_not_firefox_only():
    blocked = ("about:debugging", "Firefox only", "Closing Firefox")
    for path in (ROOT / "extension").glob("*"):
        if path.suffix not in {".js", ".html", ".css", ".json"}:
            continue
        text = path.read_text(encoding="utf-8")
        for phrase in blocked:
            assert phrase not in text, f"{path.name} still says {phrase!r}"


def test_format_time_marks():
    assert eval_js("formatTime(4)") == "0:04"
    assert eval_js("formatTime(65.4)") == "1:05.4"
    assert eval_js("formatTime(3723)") == "1:02:03"
    assert eval_js("formatTime(null)") == ""
