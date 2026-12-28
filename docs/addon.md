# Browser add-on

The add-on is the messenger. It reads the in and out marks, then sends the save to Clipper on this computer. Clipper has to be running first.

Clipper ships an unsigned add-on. Firefox Release and Beta refuse unsigned add-ons. Chrome and Edge refuse a packed extension that did not come from the Chrome Web Store. Signing steps are in [signing.md](signing.md).

## Pack the add-on

```bash
python3 scripts/pack-extension.py
```

That writes `dist/clipper.xpi`.

## Chrome or Edge

1. Open `chrome://extensions` or `edge://extensions`.
2. Turn on Developer mode.
3. Choose Load unpacked.
4. Pick the `extension` folder.

That unpacked add-on stays loaded after the browser closes.

## Firefox

Firefox ESR, Developer Edition, and Nightly can install the unsigned file after you set `xpinstall.signatures.required` to `false` in `about:config`.

1. Open `about:addons`.
2. Choose Install Add-on From File.
3. Pick `dist/clipper.xpi` or the installed `clipper.xpi`.

Firefox Release and Beta need a Mozilla-signed add-on. See [signing.md](signing.md).

## Use it

1. Start Clipper and leave the window open.
2. Open a YouTube video and refresh the tab after the add-on is loaded.
3. Press **I** for the start and **O** for the end. If the pointer is over the timeline, that time is used. Otherwise the playhead is used.
4. Open the toolbar popup and choose Save.

Quality, padding, and download mode live on the add-on settings page. In Firefox that is **about:addons → Clipper → Preferences**. In Chrome or Edge, open the Clipper details page and choose Extension options.

After a change to the add-on, pack it again if you use the `.xpi`, reload it in the browser, and refresh YouTube.
