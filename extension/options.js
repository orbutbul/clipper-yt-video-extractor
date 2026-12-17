const ext = globalThis.browser ?? globalThis.chrome;

const formatEl = document.querySelector("#format");
const qualityEl = document.querySelector("#quality");
const downloadModeEl = document.querySelector("#download-mode");
const folderEl = document.querySelector("#folder");
const browseButton = document.querySelector("#browse");
const statusEl = document.querySelector("#status");
const folderList = document.querySelector("#folder-list");
const serverLabel = document.querySelector("#server-label");
const serverOn = document.querySelector("#server-on");
const serverOff = document.querySelector("#server-off");
const serverRefresh = document.querySelector("#server-refresh");
const padBeforeEl = document.querySelector("#pad-before");
const padAfterEl = document.querySelector("#pad-after");
const nameConflictEl = document.querySelector("#name-conflict");
const serverDot = document.querySelector("#server-dot");

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

function persist() {
  const format = formatEl.value;
  const quality = qualityEl.value;
  const folder = folderEl.value.trim();
  const preset = CLIPPER_PRESETS[format];
  ext.storage.local.set({
    format,
    quality,
    downloadMode: downloadModeEl.value || "auto",
    folder,
    customFolder: folder && folder !== preset ? folder : "",
    padBefore: Number(padBeforeEl.value) || 0,
    padAfter: Number(padAfterEl.value) || 0,
    nameConflict: nameConflictEl.value === "stop" ? "stop" : "ask",
  });
}

function paintFolders(folders) {
  const unique = [];
  for (const path of [...(folders || []), ...Object.values(CLIPPER_PRESETS)]) {
    if (path && !unique.includes(path)) unique.push(path);
  }
  unique.splice(6);
  folderList.replaceChildren();
  for (const path of unique) {
    const button = document.createElement("button");
    button.type = "button";
    button.title = path;
    button.textContent = shortFolder(path);
    button.addEventListener("click", () => {
      folderEl.value = path;
      persist();
    });
    folderList.append(button);
  }
}

let serverAction = "";

function paintServer(running, phase) {
  const on = !!running;
  serverOn.classList.toggle("active", serverAction === "on" || (serverAction === "" && on));
  serverOff.classList.toggle("active", serverAction === "off" || (serverAction === "" && !on));
  serverRefresh.classList.toggle("active", serverAction === "refresh");
  if (phase) serverLabel.textContent = phase;
  else if (serverAction === "on") serverLabel.textContent = "Starting server…";
  else if (serverAction === "off") serverLabel.textContent = "Stopping server…";
  else if (serverAction === "refresh") serverLabel.textContent = "Restarting server…";
  else serverLabel.textContent = on ? "Server on" : "Server off";
  paintServerDot(serverDot, on);
}

async function probeServer() {
  try {
    const health = await fetch(`${CLIPPER_SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
    return health.ok;
  } catch {
    return false;
  }
}

async function waitForServer(wantOn, ms) {
  const deadline = Date.now() + ms;
  let up = await probeServer();
  paintServer(up);
  while (Date.now() < deadline) {
    if (wantOn === up) return up;
    await new Promise((resolve) => setTimeout(resolve, 250));
    up = await probeServer();
    paintServer(up);
  }
  return up;
}

async function controlServer(action) {
  serverAction = action;
  serverOn.disabled = true;
  serverOff.disabled = true;
  serverRefresh.disabled = true;
  const phase = action === "refresh" ? "Restarting server…" : action === "on" ? "Starting server…" : "Stopping server…";
  logToClipper("settings", `server ${action}`);
  paintServer(action === "off" ? false : await probeServer(), phase);
  setStatus(phase, "");
  try {
    const result = await ext.runtime.sendMessage({ type: "server", action });
    const up = await waitForServer(action !== "off", 8000);
    serverAction = "";
    paintServer(up);
    if (result?.error && ((action === "off" && up) || (action !== "off" && !up))) {
      setStatus(result.error, "error");
    } else {
      setStatus(up ? "Server on." : "Server off.", up ? "ok" : "");
    }
  } catch (error) {
    const up = await waitForServer(action !== "off", 3000);
    serverAction = "";
    paintServer(up);
    if ((action === "off" && !up) || (action !== "off" && up)) {
      setStatus(up ? "Server on." : "Server off.", up ? "ok" : "");
    } else {
      setStatus(error.message || "Couldn't change the server.", "error");
    }
  } finally {
    serverAction = "";
    serverOn.disabled = false;
    serverOff.disabled = false;
    serverRefresh.disabled = false;
    paintServer(await probeServer());
  }
}

formatEl.addEventListener("change", () => {
  fillQualitySelect(qualityEl, formatEl.value, defaultQuality(formatEl.value));
  const folder = folderEl.value.trim();
  if (!folder || Object.values(CLIPPER_PRESETS).includes(folder)) {
    folderEl.value = CLIPPER_PRESETS[formatEl.value];
  }
  persist();
});

qualityEl.addEventListener("change", persist);
downloadModeEl.addEventListener("change", persist);
folderEl.addEventListener("change", persist);
folderEl.addEventListener("blur", persist);
padBeforeEl.addEventListener("change", persist);
padAfterEl.addEventListener("change", persist);
nameConflictEl.addEventListener("change", persist);

browseButton.addEventListener("click", async () => {
  browseButton.disabled = true;
  setStatus("Opening the folder menu…", "");
  try {
    const result = await ext.runtime.sendMessage({ type: "browse", folder: folderEl.value });
    if (result?.error) throw new Error(result.error);
    if (result?.path) folderEl.value = result.path;
    persist();
    setStatus(result?.path ? "Folder saved." : "No folder was chosen.", result?.path ? "ok" : "");
  } catch (error) {
    setStatus(error.message || "Couldn't open the folder menu.", "error");
  } finally {
    browseButton.disabled = false;
  }
});

serverOn.addEventListener("click", () => controlServer("on"));
serverOff.addEventListener("click", () => controlServer("off"));
serverRefresh.addEventListener("click", () => controlServer("refresh"));

ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.folder?.newValue && document.activeElement !== folderEl) {
    folderEl.value = changes.folder.newValue;
  }
  if (changes.format?.newValue && changes.format.newValue !== formatEl.value) {
    formatEl.value = changes.format.newValue;
    fillQualitySelect(qualityEl, formatEl.value, qualityEl.value || defaultQuality(formatEl.value));
  }
  if (changes.quality?.newValue) qualityEl.value = changes.quality.newValue;
  if (changes.downloadMode?.newValue) downloadModeEl.value = changes.downloadMode.newValue;
  if (changes.recentFolders) paintFolders(changes.recentFolders.newValue);
});

async function restore() {
  let serverDown = false;
  try {
    const health = await fetch(`${CLIPPER_SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
    if (health.ok) {
      const body = await health.json();
      if (body.presets) Object.assign(CLIPPER_PRESETS, body.presets);
    }
  } catch {
    serverDown = true;
  }
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "downloadMode", "recentFolders", "padBefore", "padAfter", "nameConflict"]);
  formatEl.value = "mp4";
  fillQualitySelect(qualityEl, formatEl.value, stored.quality || defaultQuality(formatEl.value));
  fillDownloadModeSelect(downloadModeEl, stored.downloadMode || "auto");
  folderEl.value = stored.customFolder || stored.folder || CLIPPER_PRESETS[formatEl.value];
  padBeforeEl.value = String(Number(stored.padBefore) || 0);
  padAfterEl.value = String(Number(stored.padAfter) || 0);
  nameConflictEl.value = stored.nameConflict === "stop" ? "stop" : "ask";
  paintFolders(stored.recentFolders);
  paintServer(!serverDown);
  if (serverDown) setStatus("Clipper starts when you choose a folder or save.", "");
}

restore();
setInterval(async () => {
  if (serverAction) return;
  paintServer(await probeClipperServer());
}, 1000);
