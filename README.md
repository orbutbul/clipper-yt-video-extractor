# Clipper

Mark a start and end while a YouTube video is playing, then save that span as an mp4 or mp3 on this computer. Nothing is sent to a clip service. Firefox only delivers the save. A program already running on the machine downloads it and shows what is happening.

## What you get

- A Firefox toolbar popup: video title, file name, in and out marks, a folder, and Save
- A desktop window with the clip being saved, a queue, a rough progress bar, a log, and clips you have already saved. The window is shown in WebView2
- Downloads that run in the background. The finished file is written to the project's `clips` folder, then moved to the folder you chose

Press **I** for the start and **O** for the end. If the pointer is over the timeline, that time is used. Otherwise the playhead is used.

## What you need

| Tool | Why |
| --- | --- |
| Windows | The window, the folder picker, and the hidden download are Windows-specific |
| Python 3.11+ | The local program and the download script |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Fetches the YouTube media |
| [ffmpeg](https://ffmpeg.org/) and ffprobe | Cuts the clip |
| QuickJS or Node.js | yt-dlp's YouTube JavaScript runtime |
| Firefox 121+ | The toolbar add-on |

```powershell
py -3 -m pip install -r requirements.txt
```

A source checkout can use ffmpeg and a JavaScript runtime from `PATH`. The Windows installer ships private copies of yt-dlp, ffmpeg, ffprobe, and QuickJS.

## Install on Windows

Rebuild the installer after a Clipper change:

```powershell
.\installer\build.ps1
```

That script builds the window, downloads the pinned tools listed in `installer\tools.json` when they are missing, and writes `dist\ClipperSetup.exe`. Re-run it whenever Clipper changes. After you bump a tool version in `installer\tools.json`, re-run it with `-RefreshTools`.

`dist\ClipperSetup.exe` copies Clipper onto this PC, including the private download tools. It also tells Firefox to load the add-on every time Firefox starts, so it is still there after you close the browser. Quit Firefox completely once after installing, then open it again. Start Clipper from the desktop icon before you save.

Python 3.11 or newer has to be installed first. The installer uses the `py` launcher. The build machine also needs Node.js, because that is what builds the window.

Chrome, Edge, and the other Chromium browsers do not have Firefox's Install Add-on From File button. A normal Chrome install also refuses a packed extension that did not come from the Chrome Web Store. Turn on Developer mode at `chrome://extensions` or `edge://extensions`, choose Load unpacked, and pick the `extension` folder. That unpacked add-on stays loaded after the browser closes. Firefox's about:debugging load does not.

## Start it

Build the window once, then start Clipper:

```powershell
cd ui
npm install
npm run build
cd ..
.\Open Clipper.bat
```

That opens the Clipper window. Leave it open while you save. Closing the window stops the program that receives saves.

Load `extension/manifest.json` from `about:debugging` as a temporary add-on. After a change to the add-on, reload it there and refresh the YouTube tab.

The popup can leave the folder blank. A blank folder means the `clips` folder next to `server.py`. Typing a folder, or picking one in the Clipper window, is where the finished file is moved.

Quality, padding, and the download mode still live on the add-on settings page: **about:addons → Clipper → Preferences**.

## How a save moves

1. The add-on asks the local helper for this computer's Clipper token, then sends the link, marks, name, and folder to `http://127.0.0.1:8734`.
2. The window queues that save and runs one download at a time.
3. yt-dlp fetches the media, then ffmpeg writes the clip into the project's `clips` folder.
4. When the file is finished, Clipper moves it to the folder you chose.

The bar sits near 20% when the download starts and near 90% when that download finishes. The rest of the bar is finding the video, cutting, and moving the file. The percent is a guide, not a byte count.

Note: look for two streams messing up the loading bar. Best-quality saves often download video and audio separately, and each stream reports its own 0–100%. Reinvestigate the loading bar.

## Repository layout

```
host/agent.py        The program Firefox talks to, and the WebView2 window
ui/                  The window face: React, Tailwind, and the built files
server.py            yt-dlp and ffmpeg
extension/           Firefox add-on
host/                Native-messaging helper used by the settings page
scripts/             Build and test helpers
```

## Tests

Unit tests stay off the network.

```powershell
py -3 -m pytest -q -m "not live"
```

Live cases hit real YouTube videos and are not part of CI:

```powershell
.\scripts\run-live-tests.ps1
```

## License

MIT. See `LICENSE`.
