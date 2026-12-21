const ext = globalThis.browser ?? globalThis.chrome;

const formatEl = document.querySelector("#format");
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
const markInKeyEl = document.querySelector("#mark-in-key");
const markOutKeyEl = document.querySelector("#mark-out-key");
const inKeyLabel = document.querySelector("#in-key-label");
const outKeyLabel = document.querySelector("#out-key-label");

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

let defaultFolder = CLIPPER_DEFAULT_FOLDER;
let markKeys = { inKey: "i", outKey: "o" };
let listening = "";

function persist() {
  const choice = parseClipChoice(formatEl.value);
  const format = choice.format;
  const quality = choice.quality;
  const folder = clipSaveFolder(folderEl.value);
  if (!folder) folderEl.value = "";
  ext.storage.local.set({
    format,
    quality,
    downloadMode: downloadModeEl.value || "auto",
    folder,
    customFolder: folder,
    padBefore: Number(padBeforeEl.value) || 0,
    padAfter: Number(padAfterEl.value) || 0,
    nameConflict: nameConflictEl.value === "stop" ? "stop" : "ask",
    markInKey: markKeys.inKey,
    markOutKey: markKeys.outKey,
  });
}

function paintDefaultFolder() {
  folderEl.placeholder = CLIPPER_DEFAULT_FOLDER;
}

function paintKeyButton(button, chord, which) {
  const active = listening === which;
  button.classList.toggle("listening", active);
  button.classList.toggle("none", !active && !chord);
  button.setAttribute("aria-pressed", active ? "true" : "false");
  if (active) button.textContent = "Press a key";
  else button.textContent = clipKeyLabel(chord);
}

function paintKeys(event) {
  paintKeyButton(markInKeyEl, markKeys.inKey, "in");
  paintKeyButton(markOutKeyEl, markKeys.outKey, "out");
  if (listening && event) {
    const button = listening === "in" ? markInKeyEl : markOutKeyEl;
    button.textContent = clipHeldChordLabel(event);
  }
  inKeyLabel.textContent = clipKeyLabel(markKeys.inKey);
  outKeyLabel.textContent = clipKeyLabel(markKeys.outKey);
}

function stopListening() {
  listening = "";
  paintKeys();
}

function startListening(which) {
  listening = which;
  setStatus("Press a key. Escape clears this shortcut.", "");
  paintKeys();
  (which === "in" ? markInKeyEl : markOutKeyEl).focus();
}

function paintFolders(folders) {
  const unique = [];
  for (const path of [...(folders || []), defaultFolder, ...Object.values(CLIPPER_PRESETS)]) {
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
  else if (serverAction === "on") serverLabel.textContent = "Checking helper…";
  else if (serverAction === "off") serverLabel.textContent = "Stopping download…";
  else if (serverAction === "refresh") serverLabel.textContent = "Stopping download…";
  else serverLabel.textContent = on ? "Helper ready" : "Helper not answering";
  paintServerDot(serverDot, on);
}

async function probeServer() {
  return probeClipperServer();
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
  const phase = action === "on" ? "Checking helper…" : "Stopping download…";
  paintServer(await probeServer(), phase);
  setStatus(phase, "");
  try {
    const result = await ext.runtime.sendMessage({ type: "server", action });
    const up = await waitForServer(true, 8000);
    serverAction = "";
    paintServer(up);
    if (result?.error && !up) {
      setStatus(result.error, "error");
    } else {
      setStatus(up ? "Helper ready." : "Reload the add-on, then try again.", up ? "ok" : "error");
    }
  } catch (error) {
    const up = await waitForServer(true, 3000);
    serverAction = "";
    paintServer(up);
    if (up) setStatus("Helper ready.", "ok");
    else setStatus(error.message || "Reload the add-on, then try again.", "error");
  } finally {
    serverAction = "";
    serverOn.disabled = false;
    serverOff.disabled = false;
    serverRefresh.disabled = false;
    paintServer(await probeServer());
  }
}

formatEl.addEventListener("change", persist);
downloadModeEl.addEventListener("change", persist);
folderEl.addEventListener("change", persist);
folderEl.addEventListener("blur", persist);
padBeforeEl.addEventListener("change", persist);
padAfterEl.addEventListener("change", persist);
nameConflictEl.addEventListener("change", persist);
markInKeyEl.addEventListener("click", () => startListening("in"));
markOutKeyEl.addEventListener("click", () => startListening("out"));
markInKeyEl.addEventListener("blur", () => {
  if (listening === "in") stopListening();
});
markOutKeyEl.addEventListener("blur", () => {
  if (listening === "out") stopListening();
});

document.addEventListener("keydown", (event) => {
  if (!listening) return;
  if (event.key === "Tab") {
    stopListening();
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  if (event.repeat) return;
  if (event.key === "Escape") {
    if (listening === "in") markKeys.inKey = "";
    else markKeys.outKey = "";
    stopListening();
    persist();
    setStatus("Shortcut cleared.", "ok");
    return;
  }
  if (CLIPPER_MODIFIER_KEYS.has(clipNormalizeKeyName(event.key))) {
    paintKeys(event);
    return;
  }
  const chord = clipChordFromEvent(event);
  if (!chord || chord === "escape") return;
  const other = listening === "in" ? markKeys.outKey : markKeys.inKey;
  if (other && chord === other) {
    setStatus("That shortcut is already used for the other mark.", "error");
    paintKeys(event);
    return;
  }
  if (listening === "in") markKeys.inKey = chord;
  else markKeys.outKey = chord;
  stopListening();
  persist();
  setStatus("Shortcut saved.", "ok");
}, true);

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
  if (changes.folder && document.activeElement !== folderEl) {
    const next = changes.folder.newValue || "";
    folderEl.value = clipSaveFolder(next);
  }
  if (changes.markInKey || changes.markOutKey) {
    markKeys = clipMarkKeys({
      markInKey: changes.markInKey ? changes.markInKey.newValue : markKeys.inKey,
      markOutKey: changes.markOutKey ? changes.markOutKey.newValue : markKeys.outKey,
    });
    paintKeys();
  }
  if (changes.format?.newValue || changes.quality?.newValue) {
    const current = parseClipChoice(formatEl.value);
    fillFormatSelect(
      formatEl,
      changes.format?.newValue || current.format,
      changes.quality?.newValue || current.quality,
    );
  }
  if (changes.downloadMode?.newValue) downloadModeEl.value = changes.downloadMode.newValue;
  if (changes.recentFolders) paintFolders(changes.recentFolders.newValue);
});

async function restore() {
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "downloadMode", "recentFolders", "padBefore", "padAfter", "nameConflict", "markInKey", "markOutKey"]);
  defaultFolder = CLIPPER_DEFAULT_FOLDER;
  const format = stored.format && CLIPPER_FORMAT_LABELS[stored.format] ? stored.format : "mp4";
  fillFormatSelect(formatEl, format, stored.quality || defaultQuality(format));
  fillDownloadModeSelect(downloadModeEl, stored.downloadMode || "auto");
  paintDefaultFolder();
  folderEl.value = clipSaveFolder(stored.customFolder || stored.folder);
  padBeforeEl.value = String(Number(stored.padBefore) || 0);
  padAfterEl.value = String(Number(stored.padAfter) || 0);
  nameConflictEl.value = stored.nameConflict === "stop" ? "stop" : "ask";
  markKeys = clipMarkKeys(stored);
  paintKeys();
  paintFolders(stored.recentFolders);
  const up = await probeClipperServer();
  paintServer(up);
  if (!up) setStatus("Reload the add-on in about:debugging, then allow it to start programs.", "error");
}

restore();
setInterval(async () => {
  if (serverAction) return;
  paintServer(await probeClipperServer());
}, 1000);
