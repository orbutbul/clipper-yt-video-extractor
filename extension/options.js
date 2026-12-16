const ext = globalThis.browser ?? globalThis.chrome;

const formatEl = document.querySelector("#format");
const qualityEl = document.querySelector("#quality");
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

function paintServer(running) {
  serverLabel.textContent = running ? "Server on" : "Server off";
  serverOn.classList.toggle("active", running);
  serverOff.classList.toggle("active", !running);
  paintServerDot(serverDot, running);
}

async function probeServer() {
  try {
    const health = await fetch(`${CLIPPER_SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
    return health.ok;
  } catch {
    return false;
  }
}

async function controlServer(action) {
  serverOn.disabled = true;
  serverOff.disabled = true;
  serverRefresh.disabled = true;
  if (action === "refresh") serverLabel.textContent = "Restarting server…";
  if (action === "on") serverLabel.textContent = "Starting server…";
  if (action === "off") serverLabel.textContent = "Stopping server…";
  try {
    const result = await Promise.race([
      ext.runtime.sendMessage({ type: "server", action }),
      new Promise((_, reject) => setTimeout(() => reject(new Error("The helper didn't answer. Run scripts\\build-native-host.ps1, then reload Clipper.")), 16000)),
    ]);
    if (result?.error) setStatus(result.error, "error");
    else setStatus(result?.running ? "Server on." : "Server off.", result?.running ? "ok" : "");
    paintServer(await probeServer());
  } catch (error) {
    setStatus(error.message || "Couldn't change the server.", "error");
    paintServer(await probeServer());
  } finally {
    serverOn.disabled = false;
    serverOff.disabled = false;
    serverRefresh.disabled = false;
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
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "recentFolders", "padBefore", "padAfter", "nameConflict"]);
  formatEl.value = stored.format || "mp4";
  fillQualitySelect(qualityEl, formatEl.value, stored.quality || defaultQuality(formatEl.value));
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
  paintServerDot(serverDot, await probeClipperServer());
}, 2000);
