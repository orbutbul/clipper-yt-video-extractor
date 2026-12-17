# How Clipper runs

Firefox is only the messenger. `host/agent.py` is the program that must already be running. It listens on `127.0.0.1:8734`, keeps the queue, and shows the window. Each save starts `server.py --job` in the background. That process is the download. The window reads `host/job.json` for the log and the percent.

`Open Clipper.bat` starts the agent and the optional page on port 8765. The add-on Save button uses port 8734 only. Closing the window shuts down port 8734.

The settings page can still call the native host (`com.clipper.host`) for its folder picker. Save does not. Rebuild `host/clipper-host.exe` only when `host/host-launcher.cs` changes, and only after the add-on is unloaded.

Finished clips are written under `Downloads\Clips`, then moved to the folder on the save. An empty folder means they stay in `Downloads\Clips`.

Only mp4 is saved. Auto mode uses an HLS section download for a short clip of a long video, and a native DASH download plus an ffmpeg cut otherwise.

After an extension change: reload the add-on in `about:debugging`, then refresh the YouTube tab. A change to `agent.py` or `server.py` needs the window restarted. `server.py` is started fresh for each save.
