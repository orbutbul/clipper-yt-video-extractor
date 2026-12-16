# Clipper — YouTube video extractor

Local tool for cutting YouTube videos into named clips. It never talks to a
remote backend: a small Python server on `127.0.0.1:8765` shells out to
**yt-dlp** and **ffmpeg** on this machine.

## What you get

- A local web page for pasting links, ranges, names, and folders
- A privately loaded Firefox extension that marks in/out times on YouTube
- Background saves (no console windows)

## Dependencies

| Tool | Why | Typical install |
| --- | --- | --- |
| Python 3.11+ | Server, native messaging host | [python.org](https://www.python.org/) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Fetch YouTube media | `py -3 -m pip install -r requirements.txt` |
| [ffmpeg](https://ffmpeg.org/) + ffprobe | Accurate local cuts | WinGet `Gyan.FFmpeg` |
| [Node.js](https://nodejs.org/) | yt-dlp YouTube JS runtime | Official installer |
| Firefox 121+ | Optional in-page clipper | Optional |

Python packages are pinned in `pyproject.toml` and `requirements.txt`.
ffmpeg and Node are system tools; Clipper looks them up on `PATH`.

## Quick start

```powershell
py -3 -m pip install -r requirements.txt
.\Open Clipper.bat
```

The launcher starts the server in the background. Open
[http://127.0.0.1:8765](http://127.0.0.1:8765) if the browser does not appear.

Default save folders:

- Video (MP4 / MOV): `%USERPROFILE%\Downloads\Clips`
- Audio (MP3 / WAV): `%USERPROFILE%\Downloads\Music`

YouTube does not serve MOV or WAV. Clipper downloads the usual YouTube streams, then ffmpeg writes those containers locally.

## Firefox extension

Load `extension/manifest.json` from `about:debugging` (temporary add-on), or
run `Install Clipper in Firefox.bat` so Clipper starts with the browser.

The toolbar popup is for marking and saving. File type, quality, folder, clip
padding, name conflicts, and the local server live on the settings page: open
**Settings** in the popup, or **about:addons → Clipper → Preferences**. The
popup follows the Firefox theme when the theme API exposes colors. After a
code change, reload the temporary add-on.

Build the native host (hides helper consoles) before using Browse / Save from
the toolbar:

```powershell
.\scripts\build-native-host.ps1
```

That compiles `host/clipper-host.exe`, writes `host/firefox.json` with this
machine's path, and registers `com.clipper.host` for Firefox.

## Repository layout

```
server.py            Local HTTP API and download pipeline
index.html           Web UI
extension/           Firefox MV3 add-on
host/                Native messaging + process helper
firefox/             Autoconfig that reloads the add-on at startup
scripts/             Build and install helpers
```

## Tests

Unit tests stay off the network. They check time parsing, clip validation, and
the local HTTP API.

```powershell
py -3 -m pip install -r requirements.txt pytest
py -3 -m pytest -q
```

Live cases hit real YouTube videos through Clipper, then ffprobe-check duration
and streams. They stay off GitHub Actions. On this PC:

```powershell
.\scripts\run-live-tests.ps1
```

Cases live in `tests/live/cases.json`. Files are written to a temp folder and deleted when the suite finishes.

## License

MIT. See `LICENSE`.
