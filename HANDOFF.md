# How Clipper runs

Firefox is only the messenger. `host/agent.py` is the program that must already be running. It listens on `127.0.0.1:8734`, keeps the queue, and shows the window. Each save starts `server.py --job` in the background. A frozen standalone starts the same download with `Clipper.exe --job`. That process is the download. The window reads `host/job.json` for the log and the percent.

`Open Clipper.bat` starts the agent on port 8734 and prints a startup error if Python, the window, or that port fails. The add-on Save button uses that port only. Closing the window shuts down port 8734. Saved clips are listed in `host/history.json`.

The agent writes a token for this user when it starts. The add-on reads it through `com.clipper.host` and sends `X-Clipper-Token` with every request except `/health`. Requests without that token, from a website `Origin`, or that are not JSON are refused. The Clipper window gets the same token as an HttpOnly cookie. `/window/open` only opens folders and files Clipper already knows.

The settings page can still call the native host (`com.clipper.host`) for its folder picker. Save does not. Rebuild `host/clipper-host.exe` only when `host/host-launcher.cs` changes, and only after the add-on is unloaded.

Finished clips are written under the repo's `clips` folder, then moved to the folder on the save. An empty folder means they stay in `clips`.

Saves can be mp4 or mp3. Auto mode uses an HLS section download for a short clip of a long video, and a native DASH download plus an ffmpeg cut otherwise.

After an extension change: reload the add-on in `about:debugging`, then refresh the YouTube tab. A change to `agent.py` or `server.py` needs the window restarted. `server.py` is started fresh for each save.

To take Clipper off this computer, run `Uninstall Clipper.bat` or `python3 scripts/uninstall.py`. That undoes native-host registration, removes leftover Firefox startup files from older installs, deletes clips saved in the repo, and deletes the Clipper folder. Clips saved outside the repo stay. Shared tools stay if they were already installed, unless a `--remove` flag is set.
