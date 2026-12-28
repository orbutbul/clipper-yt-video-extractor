<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="extension/icons/128.png" />
    <img src="extension/icons/128-light.png" alt="Clipper" width="96" height="96" />
  </picture>
</p>

<h1 align="center">Clipper</h1>

<p align="center">
  Mark a start and end while a YouTube video is playing, then save that span as an mp4 or mp3 on this computer.
</p>

<p align="center">
  <a href="https://github.com/orbutbul/clipper-yt-video-extractor/releases/latest">
    <img src="https://img.shields.io/github/v/release/orbutbul/clipper-yt-video-extractor?style=for-the-badge" alt="Latest release" />
  </a>
  <a href="https://github.com/orbutbul/clipper-yt-video-extractor/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/orbutbul/clipper-yt-video-extractor/ci.yml?style=for-the-badge&label=CI" alt="CI status" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-blue?style=for-the-badge" alt="MIT license" />
  </a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS-supported-lightgrey?style=for-the-badge" alt="Windows and macOS" />
  <img src="https://img.shields.io/badge/Firefox%20%7C%20Chrome%20%7C%20Edge-121%2B-orange?style=for-the-badge" alt="Firefox, Chrome, and Edge 121+" />
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
</p>

<p align="center">
  <a href="https://github.com/orbutbul/clipper-yt-video-extractor/releases/latest">
    <img src="https://img.shields.io/badge/Download-Windows-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Download Clipper for Windows" />
  </a>
  <a href="#macos">
    <img src="https://img.shields.io/badge/Install-macOS-000000?style=for-the-badge&logo=apple&logoColor=white" alt="Install Clipper on macOS" />
  </a>
  <a href="#install-the-add-on">
    <img src="https://img.shields.io/badge/Install-browser%20add--on-FF7139?style=for-the-badge" alt="Install the browser add-on" />
  </a>
</p>

Nothing is sent to a clip service. The browser add-on only delivers the save. A program already running on the machine downloads it and shows what is happening.

## Contents

- [What you get](#what-you-get)
- [Screenshots](#screenshots)
- [Get Clipper](#get-clipper)
- [What you need](#what-you-need)
- [Package a download](#package-a-download)
- [Install on Windows](#install-on-windows)
- [Install the add-on](#install-the-add-on)
- [Start it](#start-it)
- [How Clipper runs](#how-clipper-runs)
- [How a save moves](#how-a-save-moves)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [Tests](#tests)
- [Uninstall](#uninstall)
- [Contributing](#contributing)
- [License](#license)

## What you get

- A toolbar popup in Firefox, Chrome, or Edge: video title, file name, in and out marks, a folder, and Save
- A desktop window with the clip being saved, a queue, a rough progress bar, a log, and clips you have already saved. The window is shown in WebView2
- Downloads that run in the background. The finished file is written to the project's `clips` folder, then moved to the folder you chose

Press **I** for the start and **O** for the end. If the pointer is over the timeline, that time is used. Otherwise the playhead is used.

## Screenshots

<p align="center">
  <img src="assets/screenshots/window.png" alt="Clipper window waiting for a save" width="720" />
</p>

<p align="center">
  <img src="assets/screenshots/popup.png" alt="Clipper browser popup" width="280" />
</p>

A short demo GIF can land here later: mark in, mark out, save, and the finished file.

## Get Clipper

### Windows download

1. Open the [latest release](https://github.com/orbutbul/clipper-yt-video-extractor/releases/latest).
2. Download `Clipper-standalone.zip`.
3. Unzip the folder, keep every file together, and run `Start Clipper.bat` or `Clipper.exe`.
4. Install the add-on as described in [Install the add-on](#install-the-add-on).
5. Leave the Clipper window open while you save.

The standalone package includes Python, yt-dlp, ffmpeg, and QuickJS. `START.txt` in the unzipped folder repeats these steps.

`ClipperSetup.exe` is the installer path when that file is attached to the release. Until then, build it with [Install on Windows](#install-on-windows).

### macOS

A source checkout is the current Mac path:

```bash
python3 scripts/install.py
python3 scripts/install-mac-host.py
python3 clipper.py
```

`python3 scripts/package_mac.py` freezes a runnable `dist/ClipperMac` folder on the Mac that builds it. That folder matches the Mac architecture: Intel or Apple Silicon.

### Source checkout

Use this path when you want to change Clipper, run tests, or install from the repository.

Windows:

```powershell
.\Install Clipper.bat
```

macOS:

```bash
python3 scripts/install.py
python3 scripts/install-mac-host.py
```

That records which shared tools are already on this computer, then installs Clipper's Python packages. The Mac host step lets Firefox, Chrome, and Edge talk to Clipper on this Mac.

## What you need

| Tool | Why |
| --- | --- |
| Windows or macOS | Clipper runs on both. The Windows installer is the packaged Windows path |
| Python 3.11+ | The local program and the download script, unless you use the Windows standalone zip |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Fetches the YouTube media |
| [ffmpeg](https://ffmpeg.org/) | Cuts the clip |
| QuickJS or Node.js | yt-dlp's YouTube JavaScript runtime |
| Firefox 121+, Chrome 121+, or Edge | The toolbar add-on |

A source checkout can use ffmpeg and a JavaScript runtime from `PATH`. The Windows installer ships private copies of yt-dlp, ffmpeg, and QuickJS.

## Package a download

```powershell
.\Package Clipper.bat
```

That builds the window and writes `dist\ClipperStandalone` plus `dist\Clipper-standalone.zip`. The folder contains `Clipper.exe`, the extension, the window, `START.txt`, `LICENSE`, and private copies of yt-dlp, ffmpeg, and QuickJS. The person who downloads it does not install Python. Pass `--portable-only` if you want the older Python folder instead.

To try that package without the source checkout, close any running Clipper window and run `.\Test Clipper Isolated.bat`. That copies the standalone folder to `%TEMP%\ClipperIsolatedTest`, removes Python and this repo from `PATH`, and starts only the copied `Clipper.exe`.

On macOS:

```bash
python3 scripts/package_mac.py
```

That writes `dist/ClipperMac` and `dist/ClipperMac.zip`.

After a package build, write checksums for the release files:

```bash
python3 scripts/write_checksums.py
```

That writes `dist/SHA256SUMS.txt`.

## Install on Windows

Rebuild the installer after a Clipper change:

```powershell
.\installer\build.ps1
```

That script builds the window, downloads the pinned tools listed in `installer\tools.json` when they are missing, and writes `dist\ClipperSetup.exe`. Re-run it whenever Clipper changes. After you bump a tool version in `installer\tools.json`, re-run it with `-RefreshTools`.

`dist\ClipperSetup.exe` copies Clipper onto this PC, including the private download tools and the unsigned add-on file `clipper.xpi`. Setup looks up your default browser and Firefox, including installs outside Program Files. Start Clipper from the desktop icon before you save. Then install the add-on in the browser you use. Clipper does not write files into the browser install folder.

Python 3.11 or newer has to be installed first. The installer uses the `py` launcher. The build machine also needs Node.js, because that is what builds the window.

## Install the add-on

Clipper ships an unsigned add-on. Install it once. It stays after the browser restarts. Clipper does not hook Firefox, Chrome, or Edge.

Pack the add-on from a source checkout:

```powershell
py -3 scripts\pack-extension.py
```

```bash
python3 scripts/pack-extension.py
```

That writes `dist/clipper.xpi`.

- Chrome or Edge: turn on Developer mode at `chrome://extensions` or `edge://extensions`, choose Load unpacked, and pick the `extension` folder. That unpacked add-on stays loaded after the browser closes. A normal Chrome install refuses a packed extension that did not come from the Chrome Web Store.
- Firefox: open `about:addons`, choose Install Add-on From File, and pick `dist/clipper.xpi` or the installed `clipper.xpi`. Firefox Release and Beta refuse unsigned add-ons. Firefox ESR, Developer Edition, and Nightly can install this unsigned file after you set `xpinstall.signatures.required` to `false` in `about:config`.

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

On macOS, start the same window with:

```bash
python3 clipper.py
```

Install the add-on as described above, then refresh the YouTube tab. After a change to the add-on, pack it again if you use the `.xpi`, reload it in the browser, and refresh YouTube.

The popup can leave the folder blank. A blank folder means the `clips` folder next to `server.py`. Typing a folder, or picking one in the Clipper window, is where the finished file is moved.

Quality, padding, and the download mode still live on the add-on settings page. In Firefox that is **about:addons → Clipper → Preferences**. In Chrome or Edge, open the Clipper details page and choose Extension options.

## How Clipper runs

The browser add-on is only the messenger. `clipper.py` is the program that must already be running. It listens on `127.0.0.1:8734`, keeps the queue, and shows the window. Each save starts `clipper --job` in the background. That process is the download. The window reads `host/job.json` for the log and the percent.

The add-on reads this computer's Clipper token through the native helper `com.clipper.host`. On Windows, `scripts\build-native-host.ps1` builds `host\windows\clipper-host.exe` and registers it. On macOS, `python3 scripts/install-mac-host.py` registers `host/macos/clipper-host` for Firefox, Chrome, and Edge.

## How a save moves

1. The add-on asks the local helper for this computer's Clipper token, then sends the link, marks, name, and folder to `http://127.0.0.1:8734`.
2. The window queues that save and runs one download at a time.
3. yt-dlp fetches the media, then ffmpeg writes the clip into the project's `clips` folder.
4. When the file is finished, Clipper moves it to the folder you chose.

The bar sits near 20% when the download starts and near 90% when that download finishes. The rest of the bar is finding the video, cutting, and moving the file. The percent is a guide, not a byte count.

Best-quality saves often download video and audio separately, and each stream reports its own 0–100%. The loading bar can jump while those two streams run.

## Troubleshooting

**The popup says Clipper is not running.** Start the Clipper window and leave it open. The add-on talks to `127.0.0.1:8734` on this computer.

**The popup cannot read the Clipper token.** Register the native helper. On Windows, run `scripts\build-native-host.ps1` or use the installer. On macOS, run `python3 scripts/install-mac-host.py`. Then reload the add-on and refresh YouTube.

**Save stays queued or the download fails.** Confirm yt-dlp, ffmpeg, and QuickJS or Node.js are available. The Clipper window shows missing-tool errors and the download log.

**Chrome or Edge will not install `clipper.xpi`.** Load the unpacked `extension` folder with Developer mode. Packed installs outside the Chrome Web Store are blocked.

**Firefox refuses `clipper.xpi`.** Use Firefox ESR, Developer Edition, or Nightly, and set `xpinstall.signatures.required` to `false` in `about:config`.

**A second Clipper window will not start.** Clipper keeps one listener on port 8734. Close the existing window, then start Clipper again.

More detail lives in the Clipper window log. If a save still fails, [open an issue](https://github.com/orbutbul/clipper-yt-video-extractor/issues/new/choose) with the operating system, browser, and the log lines from that save.

## Repository layout

```
clipper.py           One entry: window, browser helper, or download
host/agent.py        The program the add-on talks to, and the desktop window
ui/                  The window face: React, Tailwind, and the built files
server.py            yt-dlp and ffmpeg
extension/           Firefox, Chrome, and Edge add-on
host/                Native-messaging helper, plus Windows and Mac launchers
scripts/             Build, pack, test, and uninstall helpers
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

Use this when you want Clipper off the computer. The uninstaller stops the local program, undoes the browser add-on and native-host setup, deletes clips saved inside the Clipper folder, and deletes that folder. Clips you already moved to another folder stay where they are.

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
- Native-host registration for Firefox, Chrome, and Edge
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

1. Remove Clipper from `about:addons` in Firefox if it is still listed.
2. If you used Chrome or Edge, remove the unpacked Clipper add-on from `chrome://extensions` or `edge://extensions`.
3. If an older install left Firefox startup files behind, run `Uninstall Clipper.bat` again as administrator, or delete `clipper.cfg` and `defaults\pref\clipper-autoconfig.js` from the Firefox install folder.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports belong in [SECURITY.md](SECURITY.md). Release notes live in [CHANGELOG.md](CHANGELOG.md).

## License

MIT. See `LICENSE`.
