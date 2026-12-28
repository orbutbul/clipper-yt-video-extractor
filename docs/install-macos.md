# Install on macOS

The current Mac path is a source checkout. A frozen folder can also be built on the Mac that will match its architecture: Intel or Apple Silicon.

## Source checkout

```bash
python3 scripts/install.py
python3 scripts/install-mac-host.py
python3 clipper.py
```

`scripts/install.py` records which shared tools are already on this computer, then installs Clipper's Python packages. `scripts/install-mac-host.py` registers the native helper for Firefox, Chrome, and Edge.

Python 3.11 or newer is required. ffmpeg and QuickJS or Node.js need to be available. A source checkout can use those tools from `PATH`.

## Frozen Mac folder

```bash
python3 scripts/package_mac.py
```

That writes `dist/ClipperMac` and `dist/ClipperMac.zip`. Build this on the same kind of Mac that will run it. An Intel freeze is not an Apple Silicon app.

Then:

1. Keep the whole folder together.
2. Open `Clipper` in that folder.
3. Run `python3 scripts/install-mac-host.py` from the folder if the helper is not registered yet.
4. Load the add-on as described in [addon.md](addon.md).
5. Leave the Clipper window open while you save.

macOS may ask you to allow an unsigned app the first time it opens.

## After install

Open a YouTube video, press **I** for the start and **O** for the end, then Save. Closing the Clipper window stops the program that receives saves.
