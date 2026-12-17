# Clipper

Mark a start and end while a YouTube video is playing, then save that span as an mp4 on this computer. Nothing is sent to a clip service. Firefox only delivers the save. A program already running on the machine downloads it and shows what is happening.

## What you get

- A Firefox toolbar popup: video title, file name, in and out marks, a folder, and Save
- A desktop window with the clip being saved, a queue, a rough progress bar, a log, and clips you have already saved
- Downloads that run in the background. The finished file is written to `Downloads\Clips`, then moved to the folder you chose

Press **I** for the start and **O** for the end. If the pointer is over the timeline, that time is used. Otherwise the playhead is used.

## What you need

| Tool | Why |
| --- | --- |
| Windows | The window, the folder picker, and the hidden download are Windows-specific |
| Python 3.11+ | The local program and the download script |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Fetches the YouTube media |
| [ffmpeg](https://ffmpeg.org/) and ffprobe | Cuts the clip |
| [Node.js](https://nodejs.org/) | yt-dlp's YouTube JavaScript runtime |
| Firefox 121+ | The toolbar add-on |

```powershell
py -3 -m pip install -r requirements.txt
```

ffmpeg and Node have to be on `PATH`. They are not installed by pip.

## Start it

```powershell
.\Open Clipper.bat
```

That opens the Clipper window. Leave it open while you save. Closing the window stops the program that receives saves.

Load `extension/manifest.json` from `about:debugging` as a temporary add-on. After a change to the add-on, reload it there and refresh the YouTube tab.

The popup can leave the folder blank. A blank folder means `Downloads\Clips`. Typing a folder, or picking one in the Clipper window, is where the finished file is moved.

Quality, padding, and the download mode still live on the add-on settings page: **about:addons → Clipper → Preferences**.

There is also a local page at [http://127.0.0.1:8765](http://127.0.0.1:8765). The toolbar Save button does not use it.

## How a save moves

1. The add-on sends the link, marks, name, and folder to `http://127.0.0.1:8734`.
2. The window queues that save and runs one download at a time.
3. yt-dlp fetches the media, then ffmpeg writes the clip into `Downloads\Clips`.
4. When the file is finished, Clipper moves it to the folder you chose.

The bar sits near 20% when the download starts and near 90% when that download finishes. The rest of the bar is finding the video, cutting, and moving the file. The percent is a guide, not a byte count.

## Repository layout

```
host/agent.py        The program Firefox talks to, and the window
server.py            yt-dlp and ffmpeg
extension/           Firefox add-on
index.html           Optional local page on port 8765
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
