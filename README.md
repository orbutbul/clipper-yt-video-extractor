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
| [ffmpeg](https://ffmpeg.org/) | Cuts the clip |
| QuickJS or Node.js | yt-dlp's YouTube JavaScript runtime |
| Firefox 121+ | The toolbar add-on |

```powershell
.\Install Clipper.bat
```

On macOS:

```bash
python3 scripts/install.py
```

That records which shared tools are already on this computer, then installs Clipper's Python packages.

A source checkout can use ffmpeg and a JavaScript runtime from `PATH`. The Windows installer ships private copies of yt-dlp, ffmpeg, and QuickJS.

## Package a download

```powershell
.\Package Clipper.bat
```

That builds the window and writes `dist\ClipperStandalone` plus `dist\Clipper-standalone.zip`. The folder contains `Clipper.exe`, the extension, the window, and private copies of yt-dlp, ffmpeg, and QuickJS. The person who downloads it does not install Python. Pass `--portable-only` if you want the older Python folder instead.

To try that package without the source checkout, close any running Clipper window and run `.\Test Clipper Isolated.bat`. That copies the standalone folder to `%TEMP%\ClipperIsolatedTest`, removes Python and this repo from `PATH`, and starts only the copied `Clipper.exe`.

## Install on Windows

Rebuild the installer after a Clipper change:

```powershell
.\installer\build.ps1
```

That script builds the window, downloads the pinned tools listed in `installer\tools.json` when they are missing, and writes `dist\ClipperSetup.exe`. Re-run it whenever Clipper changes. After you bump a tool version in `installer\tools.json`, re-run it with `-RefreshTools`.

`dist\ClipperSetup.exe` copies Clipper onto this PC, including the private download tools. Setup looks up your default browser and Firefox, including installs outside Program Files. After a signed Clipper add-on is installed, it stays in Firefox across restarts. Start Clipper from the desktop icon before you save.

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

That opens the Clipper window. Leave it open while you save. Closing the window stops the program that receives saves. If Clipper cannot start, `Open Clipper.bat` keeps the error on screen. The gear in the Clipper window opens Settings, where you can click Firefox, Chrome, Edge, or Brave.

Load `extension/manifest.json` from `about:debugging` as a temporary add-on while developing. After a change to the add-on, reload it there and refresh the YouTube tab. A signed add-on from Mozilla is what keeps Clipper installed after Firefox restarts.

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
scripts/             Build, test, and uninstall helpers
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

## Uninstall

Use this when you want Clipper off the computer. The uninstaller stops the local program, undoes the Firefox and native-host setup, deletes clips saved inside the Clipper folder, and deletes that folder. Clips you already moved to another folder stay where they are.

### Before you start

1. Close the Clipper window.
2. If you saved clips into the repo's `clips` folder and want to keep them, copy them somewhere else first. Uninstall deletes that folder.
3. If you want to see the plan before anything is removed, run a dry run first.

Windows dry run:

```powershell
.\Uninstall Clipper.bat --dry-run
```

macOS dry run:

```bash
python3 scripts/uninstall.py --dry-run
```

The dry run prints every file, registration, package, and folder that would be removed. It does not delete anything.

### Uninstall a source checkout

On Windows, double-click `Uninstall Clipper.bat`, or run:

```powershell
.\Uninstall Clipper.bat
```

From a Windows terminal:

```powershell
py -3 scripts\uninstall.py
```

On macOS:

```bash
python3 scripts/uninstall.py
```

The script asks for confirmation. Pass `--yes` to skip that prompt:

```powershell
py -3 scripts\uninstall.py --yes
```

```bash
python3 scripts/uninstall.py --yes
```

By default this deletes the Clipper folder you ran it from. Pass `--keep-repo` if you want the source files to stay.

### Uninstall the Windows installer copy

If Clipper was installed with `ClipperSetup.exe`, use Windows Settings → Apps → Clipper → Uninstall, or run `Uninstall Clipper.bat` from the install folder. That path removes the installed copy under Program Files. It does not delete a separate source checkout.

If an older Clipper install left Firefox startup files behind, Windows may ask for permission to remove them. Allow that prompt. If those files stay behind, Firefox can fail to start.

### What uninstall removes

- The running Clipper window and download processes
- Leftover Firefox startup files from older Clipper installs: `clipper.cfg` and `clipper-autoconfig.js`
- Native-host registration for Firefox, and for Chrome or Edge if that helper was registered
- Desktop and Start menu shortcuts
- Clipper's app-data folder, including the local token and any yt-dlp copy Clipper updated for itself
- Clips saved in the repo's `clips` folder
- Generated files such as `ui\node_modules`, `tools`, and build output
- The Clipper folder itself, unless `--keep-repo` is set
- The Clipper Python package, if it was installed

### What uninstall leaves alone

- Clips saved outside the Clipper folder, including a folder you picked in the popup or the Clipper window
- Python, Firefox, and Node.js, unless you pass a `--remove` flag for that tool
- ffmpeg, yt-dlp, QuickJS, and pywebview, if they were already on this computer before Clipper was installed
- Any shared tool, if Clipper has no install snapshot. In that case uninstall keeps those tools unless you pass a `--remove` flag

The install snapshot is written by `Install Clipper.bat`, `python3 scripts/install.py`, the Windows installer, or the Mac host installer. It records which shared tools were already present. Uninstall uses that record so it only removes ffmpeg, yt-dlp, QuickJS, or pywebview when they were missing beforehand.

### Shared-tool flags

Keep a tool even if Clipper would otherwise remove it:

```powershell
py -3 scripts\uninstall.py --keep-ffmpeg --keep-yt-dlp --keep-quickjs --keep-pywebview
```

Remove a tool even if it was already installed:

```powershell
py -3 scripts\uninstall.py --remove-ffmpeg --remove-yt-dlp --remove-quickjs --remove-pywebview
```

Python, Firefox, and Node.js stay unless you ask for them to go:

```powershell
py -3 scripts\uninstall.py --remove-python --remove-firefox --remove-node
```

`--keep-python`, `--keep-firefox`, and `--keep-node` are accepted as well. `--keep-packages` leaves Clipper's Python packages installed. `--keep-repo` leaves the source folder, but still deletes clips saved in that folder's `clips` directory.

On macOS, use `python3 scripts/uninstall.py` with the same flags.

### After uninstall

1. Open `about:addons` and remove Clipper if it is listed.
2. If you used Chrome or Edge, remove the unpacked Clipper add-on from `chrome://extensions` or `edge://extensions`.
3. If an older install left Firefox startup files behind and Windows asked for permission, run `Uninstall Clipper.bat` again as administrator, or delete `clipper.cfg` and `defaults\pref\clipper-autoconfig.js` from the Firefox install folder.

## License

MIT. See `LICENSE`.
