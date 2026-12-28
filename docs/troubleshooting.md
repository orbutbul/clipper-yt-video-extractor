# Troubleshooting

## The popup says Clipper is not running

Start the Clipper window and leave it open. The add-on talks to `127.0.0.1:8734` on this computer. Closing the window stops the program that receives saves.

## The popup cannot read the Clipper token

Register the native helper.

- Windows source checkout: `scripts\build-native-host.ps1`
- Windows installer: run `ClipperSetup.exe`
- macOS: `python3 scripts/install-mac-host.py`

Then reload the add-on and refresh YouTube.

## Save stays queued or the download fails

Confirm yt-dlp, ffmpeg, and QuickJS or Node.js are available. The Clipper window shows missing-tool errors and the download log.

Best-quality saves often download video and audio separately. The percent is a guide, not a byte count, and it can jump while those two streams run.

## Chrome or Edge will not install clipper.xpi

Load the unpacked `extension` folder with Developer mode. Packed installs outside the Chrome Web Store are blocked. A store-signed build is described in [signing.md](signing.md).

## Firefox refuses clipper.xpi

Firefox Release and Beta refuse unsigned add-ons. Use a Mozilla-signed build, or use Firefox ESR, Developer Edition, or Nightly with `xpinstall.signatures.required` set to `false`.

## A second Clipper window will not start

Clipper keeps one listener on port 8734. Close the existing window, then start Clipper again.

## The finished file is not in the folder you expected

A blank popup folder writes to the Clipper `clips` folder first, then moves the file to the folder you chose. Clips already moved to another folder stay there after uninstall.

If a save still fails, open an issue with the operating system, browser, install path, and the Clipper window log.
