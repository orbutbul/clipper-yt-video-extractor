"""Read clip duration and stream details with ffmpeg."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import server

FORMAT_BITRATE = re.compile(r"Duration:.*?bitrate:\s*(\d+)\s*kb/s")
VIDEO = re.compile(
    r"Stream #.*Video:\s*([A-Za-z0-9_]+).*?(\d{2,5})x(\d{2,5})(?:.*?(\d+)\s*kb/s)?"
)
AUDIO = re.compile(
    r"Stream #.*Audio:\s*([A-Za-z0-9_]+).*?(\d+)\s*Hz(?:.*?(\d+)\s*kb/s)?"
)


def ffmpeg_ok() -> bool:
    return shutil.which("ffmpeg") is not None or server.tool_file("ffmpeg") is not None


def ffmpeg_bin() -> str:
    found = server.tool_file("ffmpeg")
    return str(found) if found is not None else "ffmpeg"


def ffmpeg_info(path: Path) -> str:
    result = subprocess.run(
        [ffmpeg_bin(), "-hide_banner", "-i", str(path)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **server.hidden_kwargs(),
    )
    text = (result.stderr or "") + "\n" + (result.stdout or "")
    if "Duration:" not in text and "Stream #" not in text:
        raise AssertionError(text.strip() or "ffmpeg could not read that file")
    return text


def probe(path: Path) -> dict:
    text = ffmpeg_info(path)
    duration = server.parse_ffmpeg_duration(text)
    format_bitrate = FORMAT_BITRATE.search(text)
    streams: list[dict] = []
    for line in text.splitlines():
        video = VIDEO.search(line)
        if video:
            codec, _width, height, bitrate = video.groups()
            stream = {"codec_type": "video", "codec_name": codec, "height": int(height)}
            if bitrate:
                stream["bit_rate"] = int(bitrate) * 1000
            streams.append(stream)
            continue
        audio = AUDIO.search(line)
        if audio:
            codec, sample_rate, bitrate = audio.groups()
            stream = {
                "codec_type": "audio",
                "codec_name": codec,
                "sample_rate": int(sample_rate),
            }
            if bitrate:
                stream["bit_rate"] = int(bitrate) * 1000
            streams.append(stream)
    info: dict = {"format": {}, "streams": streams}
    if duration is not None:
        info["format"]["duration"] = str(duration)
    if format_bitrate:
        info["format"]["bit_rate"] = str(int(format_bitrate.group(1)) * 1000)
    return info
