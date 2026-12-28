# Sign the add-on for Firefox and Chrome

Clipper currently ships an unsigned add-on. Store signing is what lets ordinary Firefox, Chrome, and Edge installs keep the add-on without developer settings.

You cannot sign a Firefox add-on yourself. Mozilla signs it. Chrome signs a Web Store listing after review. Edge can use the Chrome Web Store listing or its own Edge Add-ons store.

## Before you submit

Clipper's add-on talks to a program on `127.0.0.1`, uses native messaging, and saves YouTube clips. Store reviewers will look at that closely.

- Firefox ID is currently `clipper@localhost`. Change it to a real ID such as `clipper@your-domain` before an AMO submission, and keep that ID forever after.
- Chrome's `manifest.json` includes a `key` so unpacked installs keep a stable ID. Remove `key` before a Chrome Web Store upload. The store assigns the published ID.
- Native messaging still has to be registered by the Clipper installer or `scripts/install-mac-host.py`. The store add-on does not install the desktop program.
- YouTube's terms restrict downloading. Chrome Web Store and Mozilla can reject or later disable an add-on whose purpose is saving YouTube media. Plan for that review risk before you pay for accounts or promise a store install.

## Firefox

Release and Beta Firefox install only Mozilla-signed add-ons.

1. Create a Firefox Add-ons account at [addons.mozilla.org](https://addons.mozilla.org/).
2. Open the [Developer Hub](https://addons.mozilla.org/developers/).
3. Submit the add-on. Choose **On this site** to list it on AMO, or **On your own** to get a signed `.xpi` you host yourself.
4. Upload a zip of the `extension` folder, with `manifest.json` at the root.
5. Wait for automated signing. Unlisted signing is often automatic. A listed add-on can wait for review.

From a terminal, after you create API credentials on AMO:

```bash
npx web-ext sign --source-dir extension --channel=unlisted --api-key=YOUR_JWT_ISSUER --api-secret=YOUR_JWT_SECRET
```

`--channel=unlisted` returns a signed file you can attach to a GitHub release. `--channel=listed` publishes on AMO.

Firefox updates a listed add-on from AMO. A self-hosted signed add-on needs its own update URL in `browser_specific_settings.gecko.update_url`.

Unsigned installs still work in Firefox ESR, Developer Edition, and Nightly after `xpinstall.signatures.required` is set to `false`.

Official notes: [Signing and distribution overview](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/).

## Chrome

A normal Chrome install will not keep a packed extension that did not come from the Chrome Web Store. Load unpacked is the current developer path.

1. Turn on 2-Step Verification on the Google account you will publish with.
2. Register at the [Chrome Developer Dashboard](https://chrome.google.com/webstore/devconsole) and pay the one-time $5 developer fee.
3. Zip the contents of `extension/`, with `manifest.json` at the root. Remove the `key` field first.
4. Click **Add new item** and upload the zip.
5. Fill in the Store Listing, Privacy, and Distribution tabs.
6. Submit for review.

You can publish as public, unlisted, or private. All three go through review. Unlisted is the usual choice if you want a store-signed install without a public listing.

New publisher accounts start with a small published-item limit. Check the dashboard for the current number.

Official notes: [Publish in the Chrome Web Store](https://developer.chrome.com/docs/webstore/publish).

## Edge

Edge can install from the Chrome Web Store if that option is enabled, or from [Microsoft Edge Add-ons](https://partner.microsoft.com/dashboard/microsoftedge). The Edge listing is a separate submission. Load unpacked still works for local testing.

## What stays local either way

A signed add-on still needs Clipper running on the computer. Signing only lets the browser keep the add-on. The desktop program, native helper, yt-dlp, and ffmpeg stay outside the store package.
