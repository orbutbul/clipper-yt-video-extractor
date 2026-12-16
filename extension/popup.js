const ext = globalThis.browser ?? globalThis.chrome;

const QUALITY = {
  mp4: [["1080", "1080p"], ["720", "720p"], ["480", "480p"], ["best", "Best available"]],
  mp3: [["320", "320 kbps"], ["192", "192 kbps"], ["128", "128 kbps"]],
};

const SERVER = "http://127.0.0.1:8765";

const PRESETS = {
  mp4: "C:\\Users\\Or\\Downloads\\Clips",
  mp3: "C:\\Users\\Or\\Downloads\\Music",
};

const titleEl = document.querySelector("#title");
const marksEl = document.querySelector("#marks");
const nameEl = document.querySelector("#name");
const formatEl = document.querySelector("#format");
const qualityEl = document.querySelector("#quality");
const folderEl = document.querySelector("#folder");
const statusEl = document.querySelector("#status");
const saveButton = document.querySelector("#save");
const clearButton = document.querySelector("#clear");
const browseButton = document.querySelector("#browse");
const serverLabel = document.querySelector("#server-label");
const serverOn = document.querySelector("#server-on");
const serverOff = document.querySelector("#server-off");
const serverRefresh = document.querySelector("#server-refresh");
const folderList = document.querySelector("#folder-list");
const folderSuggestions = document.querySelector("#folder-suggestions");
const recentBox = document.querySelector("#recent");
const recentList = document.querySelector("#recent-list");

let current = null;
let tabId = null;

function formatTime(seconds) {
  if (seconds == null || !Number.isFinite(seconds)) return "";
  const rounded = Math.round(Math.max(0, seconds) * 10) / 10;
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const secs = Math.round((rounded - hours * 3600 - minutes * 60) * 10) / 10;
  const secText = Number.isInteger(secs) ? String(secs).padStart(2, "0") : secs.toFixed(1).padStart(4, "0");
  if (hours) return `${hours}:${String(minutes).padStart(2, "0")}:${secText}`;
  return `${minutes}:${secText}`;
}

function fillQuality(preferred) {
  const options = QUALITY[formatEl.value];
  qualityEl.replaceChildren();
  for (const [value, label] of options) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    qualityEl.append(option);
  }
  if (options.some(([value]) => value === preferred)) qualityEl.value = preferred;
}

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

function render(state) {
  current = state;
  if (!state?.url) {
    titleEl.textContent = "Open a YouTube video";
    marksEl.textContent = "Press I for the start and O for the end.";
    saveButton.disabled = true;
    return;
  }
  titleEl.textContent = state.title || "YouTube video";
  const start = formatTime(state.inTime);
  const end = formatTime(state.outTime);
  if (start && end) marksEl.textContent = `${start} to ${end}`;
  else if (start) marksEl.textContent = `In ${start}. Press O for the end.`;
  else if (end) marksEl.textContent = `Out ${end}. Press I for the start.`;
  else marksEl.textContent = "Hover the timeline, then press I or O. Off the timeline, they use the current time.";
  saveButton.disabled = state.inTime == null || state.outTime == null || state.outTime <= state.inTime;
  if (state.inTime != null && state.outTime != null && state.outTime <= state.inTime) {
    setStatus("The end has to come after the start.", "error");
  }
}

async function youtubeTab() {
  const [active] = await ext.tabs.query({ active: true, currentWindow: true });
  if (active?.url?.includes("youtube.com")) return active;
  const tabs = await ext.tabs.query({ url: ["*://*.youtube.com/*", "*://youtube.com/*"] });
  return tabs.find((tab) => tab.active) || tabs[0] || active || null;
}

async function loadState() {
  const tab = await youtubeTab();
  tabId = tab?.id ?? null;
  if (!tab?.url || !tab.url.includes("youtube.com")) {
    render(null);
    setStatus("Switch to the YouTube tab, mark the clip, then open this menu.", "");
    return;
  }
  try {
    const state = await ext.tabs.sendMessage(tab.id, { type: "get" });
    render(state);
  } catch {
    render(null);
    setStatus("Refresh the YouTube tab, then open Clipper again.", "error");
  }
}

function shortFolder(path) {
  const parts = String(path || "").split(/[/\\]/).filter(Boolean);
  return parts.slice(-2).join("\\") || path;
}

function paintFolders(folders) {
  const unique = [];
  for (const path of [...(folders || []), PRESETS.mp4, PRESETS.mp3]) {
    if (path && !unique.includes(path)) unique.push(path);
  }
  unique.splice(3);
  folderList.replaceChildren();
  folderSuggestions.hidden = false;
  for (const path of unique) {
    const button = document.createElement("button");
    button.type = "button";
    button.title = path;
    button.textContent = shortFolder(path);
    button.addEventListener("click", () => {
      folderEl.value = path;
      ext.storage.local.set({ folder: path, customFolder: path });
    });
    folderList.append(button);
  }
}

function paintRecent(saves) {
  const items = (saves || []).slice(0, 3);
  recentList.replaceChildren();
  recentBox.hidden = false;
  if (!items.length) {
    const empty = document.createElement("li");
    empty.className = "clip-video";
    empty.textContent = "Nothing saved yet.";
    recentList.append(empty);
    return;
  }
  for (const save of items) {
    const row = document.createElement("li");
    const name = document.createElement("div");
    name.className = "clip-name";
    name.textContent = save.name || save.videoTitle || "Untitled";
    const video = document.createElement("div");
    video.className = "clip-video";
    video.textContent = save.videoTitle || "YouTube video";
    const times = document.createElement("div");
    times.className = "clip-times";
    times.textContent = `${save.start || "?"} to ${save.end || "?"}`;
    row.append(name, video, times);
    recentList.append(row);
  }
}

ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.folder?.newValue) folderEl.value = changes.folder.newValue;
  if (changes.clipName && document.activeElement !== nameEl) nameEl.value = changes.clipName.newValue || "";
  if (changes.saveStatus) setStatus(changes.saveStatus.newValue || "", changes.saveKind?.newValue || "");
  if (changes.recentFolders) paintFolders(changes.recentFolders.newValue);
  if (changes.recentSaves) paintRecent(changes.recentSaves.newValue);
});

formatEl.addEventListener("change", () => {
  fillQuality(formatEl.value === "mp3" ? "192" : "1080");
  const folder = folderEl.value.trim();
  if (!folder || Object.values(PRESETS).includes(folder)) {
    folderEl.value = PRESETS[formatEl.value];
    ext.storage.local.set({ folder: folderEl.value, customFolder: "" });
  }
  ext.storage.local.set({ format: formatEl.value, quality: qualityEl.value });
});

nameEl.addEventListener("input", () => {
  ext.storage.local.set({ clipName: nameEl.value });
});

browseButton.addEventListener("click", async () => {
  ext.storage.local.set({ clipName: nameEl.value });
  browseButton.disabled = true;
  setStatus("Opening the folder menu…", "");
  try {
    const result = await ext.runtime.sendMessage({ type: "browse", folder: folderEl.value });
    if (result?.error) throw new Error(result.error);
    if (result?.path) folderEl.value = result.path;
    setStatus(result?.path ? "" : "No folder was chosen.", "");
  } catch (error) {
    setStatus(error.message || "Couldn't open the folder menu.", "error");
  } finally {
    browseButton.disabled = false;
  }
});

clearButton.addEventListener("click", async () => {
  if (tabId == null) return;
  const state = await ext.tabs.sendMessage(tabId, { type: "clear" });
  render(state);
  setStatus("Marks cleared.", "");
});

saveButton.addEventListener("click", async () => {
  if (!current?.url || current.inTime == null || current.outTime == null) return;
  saveButton.disabled = true;
  setStatus("Saving…", "");
  try {
    const result = await ext.runtime.sendMessage({
      type: "save",
      clip: {
        url: current.url,
        format: formatEl.value,
        quality: qualityEl.value,
        folder: folderEl.value.trim(),
        name: nameEl.value.trim(),
        videoTitle: current.title || "",
        start: formatTime(current.inTime),
        end: formatTime(current.outTime),
      },
    });
    if (result?.error) setStatus(result.error, "error");
    else if (result?.message) {
      setStatus(result.message, "ok");
      nameEl.value = "";
      ext.storage.local.set({ clipName: "" });
    }
  } catch (error) {
    setStatus(error.message || "The clip wasn't saved.", "error");
  } finally {
    saveButton.disabled = false;
  }
});

async function restoreSettings() {
  let serverDown = false;
  try {
    const health = await fetch(`${SERVER}/api/health`);
    if (health.ok) {
      const body = await health.json();
      if (body.presets) {
        PRESETS.mp4 = body.presets.mp4;
        PRESETS.mp3 = body.presets.mp3;
      }
    }
  } catch {
    serverDown = true;
  }
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "saveStatus", "saveKind", "jobId", "recentSaves", "recentFolders", "clipName"]);
  formatEl.value = stored.format || "mp4";
  fillQuality(stored.quality || (formatEl.value === "mp3" ? "192" : "1080"));
  folderEl.value = stored.customFolder || stored.folder || PRESETS[formatEl.value];
  nameEl.value = stored.clipName || "";
  paintFolders(stored.recentFolders);
  paintRecent(stored.recentSaves);
  if (stored.saveStatus) setStatus(stored.saveStatus, stored.saveKind || "");
  else if (serverDown) setStatus("Clipper starts when you choose a folder or save.", "");
  if (stored.jobId && stored.saveKind !== "ok" && stored.saveKind !== "error") {
    ext.runtime.sendMessage({ type: "resume" }).catch(() => {});
  }
  paintServer(!serverDown);
}

function paintServer(running) {
  serverLabel.textContent = running ? "Server on" : "Server off";
  serverOn.classList.toggle("active", running);
  serverOff.classList.toggle("active", !running);
}

async function probeServer() {
  try {
    const health = await fetch(`${SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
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
    const result = await ext.runtime.sendMessage({ type: "server", action });
    if (result?.error) setStatus(result.error, "error");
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

serverOn.addEventListener("click", () => controlServer("on"));
serverOff.addEventListener("click", () => controlServer("off"));
serverRefresh.addEventListener("click", () => controlServer("refresh"));

restoreSettings().then(loadState);
