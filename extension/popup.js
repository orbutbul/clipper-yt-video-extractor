const ext = globalThis.browser ?? globalThis.chrome;

const titleEl = document.querySelector("#title");
const marksEl = document.querySelector("#marks");
const nameEl = document.querySelector("#name");
const statusEl = document.querySelector("#status");
const defaultsEl = document.querySelector("#defaults");
const saveButton = document.querySelector("#save");
const clearButton = document.querySelector("#clear");
const settingsButton = document.querySelector("#settings");
const folderEl = document.querySelector("#folder");
const browseButton = document.querySelector("#browse");
const recentBox = document.querySelector("#recent");
const recentList = document.querySelector("#recent-list");
const progressBox = document.querySelector("#progress");
const progressBar = document.querySelector("#progress-bar");
const progressLabel = document.querySelector("#progress-label");
const serverDot = document.querySelector("#server-dot");

let current = null;
let tabId = null;
let saveDefaults = {
  format: "mp4",
  quality: "1080",
  folder: CLIPPER_PRESETS.mp4,
  padBefore: 0,
  padAfter: 0,
  nameConflict: "ask",
  downloadMode: "auto",
};

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

function paintDefaults() {
  const kind = CLIPPER_FORMAT_LABELS[saveDefaults.format] || saveDefaults.format;
  const quality = qualityLabel(saveDefaults.format, saveDefaults.quality);
  const pads = [];
  if (saveDefaults.padBefore) pads.push(`-${saveDefaults.padBefore}s`);
  if (saveDefaults.padAfter) pads.push(`+${saveDefaults.padAfter}s`);
  const mode = downloadModeLabel(saveDefaults.downloadMode);
  defaultsEl.textContent = `${kind}, ${quality}, ${mode}${pads.length ? ` (${pads.join(" / ")})` : ""}`;
}

function paintProgress(percent, text) {
  const show = percent != null && Number.isFinite(Number(percent));
  const label = text || (show ? `${Math.round(Number(percent))}%` : "");
  progressBox.hidden = !show && !label;
  if (progressBox.hidden) return;
  const value = show ? Math.max(0, Math.min(100, Number(percent))) : 0;
  progressBar.style.width = `${value}%`;
  progressLabel.textContent = label;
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
  saveButton.disabled = !clipSaveAllowed(state.inTime, state.outTime);
  if (state.inTime != null && state.outTime != null && !clipSaveAllowed(state.inTime, state.outTime)) {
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
    const dest = save.folder || save.path;
    if (dest) {
      const link = document.createElement("button");
      link.type = "button";
      link.className = "clip-dest";
      link.title = dest;
      link.textContent = shortFolder(save.folder || dest);
      link.addEventListener("click", async () => {
        setStatus("Opening the folder menu…", "");
        try {
          const result = await ext.runtime.sendMessage({ type: "browse", folder: save.folder || saveDefaults.folder });
          if (result?.error) throw new Error(result.error);
          if (result?.path) {
            saveDefaults.folder = result.path;
            paintDefaults();
            setStatus(`New save folder: ${shortFolder(result.path)}`, "ok");
          } else {
            setStatus("No folder was chosen.", "");
          }
        } catch (error) {
          setStatus(error.message || "Couldn't open the folder menu.", "error");
        }
      });
      row.append(link);
    }
    recentList.append(row);
  }
}

function applyStored(stored) {
  const format = stored.format || "mp4";
  saveDefaults = {
    format,
    quality: stored.quality || defaultQuality(format),
    folder: stored.customFolder || stored.folder || CLIPPER_PRESETS[format],
    padBefore: Number(stored.padBefore) || 0,
    padAfter: Number(stored.padAfter) || 0,
    nameConflict: stored.nameConflict === "stop" ? "stop" : "ask",
    downloadMode: stored.downloadMode || "auto",
  };
  paintDefaults();
  if (folderEl && document.activeElement !== folderEl) folderEl.value = saveDefaults.folder;
}

ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.clipName && document.activeElement !== nameEl) nameEl.value = changes.clipName.newValue || "";
  if (changes.saveStatus || changes.saveKind || changes.saveProgress || changes.saveProgressText) {
    ext.storage.local.get(["saveStatus", "saveKind", "saveProgress", "saveProgressText"]).then((stored) => {
      setStatus(stored.saveStatus || "", stored.saveKind || "");
      paintProgress(stored.saveProgress, stored.saveProgressText);
    });
  }
  if (changes.recentSaves) paintRecent(changes.recentSaves.newValue);
  if (changes.format || changes.quality || changes.folder || changes.customFolder || changes.padBefore || changes.padAfter || changes.nameConflict || changes.downloadMode) {
    ext.storage.local.get(["folder", "customFolder", "format", "quality", "downloadMode", "padBefore", "padAfter", "nameConflict"]).then(applyStored);
  }
});

nameEl.addEventListener("input", () => {
  ext.storage.local.set({ clipName: nameEl.value });
});

function persistFolder(path) {
  const folder = String(path || "").trim();
  if (!folder) return;
  saveDefaults.folder = folder;
  folderEl.value = folder;
  paintDefaults();
  ext.storage.local.set({ folder, customFolder: folder });
}

folderEl.addEventListener("change", () => persistFolder(folderEl.value));
folderEl.addEventListener("blur", () => persistFolder(folderEl.value));

browseButton.addEventListener("click", async () => {
  browseButton.disabled = true;
  setStatus("Opening the folder menu…", "");
  try {
    const result = await ext.runtime.sendMessage({ type: "browse", folder: folderEl.value || saveDefaults.folder });
    if (result?.error) throw new Error(result.error);
    if (result?.path) {
      persistFolder(result.path);
      setStatus(`Saving to ${shortFolder(result.path)}`, "ok");
    } else {
      setStatus("No folder was chosen.", "");
    }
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

async function resolveClipName(name) {
  if (!name) return name;
  const result = await ext.runtime.sendMessage({
    type: "exists",
    folder: folderEl.value.trim() || saveDefaults.folder,
    name,
    format: saveDefaults.format,
  });
  if (result?.error) {
    if (/not found/i.test(result.error)) return name;
    throw new Error(result.error);
  }
  if (!result?.exists) return name;
  if (saveDefaults.nameConflict === "stop") {
    throw new Error(`${name} is already in that folder. Change the name or the folder in Settings.`);
  }
  const next = window.prompt(`“${name}” is already in that folder. Type a new name, or cancel.`, `${name} 2`);
  if (!next || !next.trim()) throw new Error("Save cancelled.");
  return resolveClipName(next.trim());
}

saveButton.addEventListener("click", async () => {
  if (!current?.url || current.inTime == null || current.outTime == null) return;
  saveButton.disabled = true;
  setStatus("Saving…", "");
  paintProgress(0, "Starting…");
  logToClipper("popup", `save ${formatTime(current.inTime)}-${formatTime(current.outTime)} ${saveDefaults.quality}`);
  try {
    const name = await resolveClipName(nameEl.value.trim());
    const padded = applyPadding(current.inTime, current.outTime, saveDefaults.padBefore, saveDefaults.padAfter);
    const result = await ext.runtime.sendMessage({
      type: "save",
      clip: {
        url: current.url,
        format: saveDefaults.format,
        quality: saveDefaults.quality,
        folder: folderEl.value.trim() || saveDefaults.folder,
        name,
        videoTitle: current.title || "",
        start: formatTime(padded.start),
        end: formatTime(padded.end),
        pad_before: 0,
        pad_after: 0,
        name_conflict: saveDefaults.nameConflict,
        download_mode: saveDefaults.downloadMode || "auto",
      },
    });
    if (result?.error) setStatus(result.error, "error");
    else if (result?.message) {
      setStatus(result.message, "ok");
      paintProgress(null, "");
      nameEl.value = "";
      ext.storage.local.set({ clipName: "" });
    }
  } catch (error) {
    setStatus(error.message || "The clip wasn't saved.", "error");
    paintProgress(null, "");
  } finally {
    saveButton.disabled = false;
  }
});

settingsButton.addEventListener("click", () => {
  if (ext.runtime.openOptionsPage) {
    ext.runtime.openOptionsPage();
    return;
  }
  window.open(ext.runtime.getURL("options.html"));
});

async function refreshServerDot() {
  paintServerDot(serverDot, await probeClipperServer());
}

async function restoreSettings() {
  try {
    const health = await fetch(`${CLIPPER_SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
    paintServerDot(serverDot, health.ok);
    if (health.ok) {
      const body = await health.json();
      if (body.presets) Object.assign(CLIPPER_PRESETS, body.presets);
    }
  } catch {
    paintServerDot(serverDot, false);
  }
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "downloadMode", "saveStatus", "saveKind", "jobId", "recentSaves", "clipName", "padBefore", "padAfter", "nameConflict", "saveProgress", "saveProgressText"]);
  if (stored.format && stored.format !== "mp4") stored.format = "mp4";
  applyStored(stored);
  nameEl.value = stored.clipName || "";
  paintRecent(stored.recentSaves);
  paintProgress(stored.saveProgress, stored.saveProgressText);
  if (stored.saveStatus) setStatus(stored.saveStatus, stored.saveKind || "");
  if (stored.jobId && stored.saveKind !== "ok" && stored.saveKind !== "error") {
    ext.runtime.sendMessage({ type: "resume" }).catch(() => {});
  }
}

async function watchRunningJob() {
  const stored = await ext.storage.local.get(["jobId", "saveKind"]);
  if (!stored.jobId || stored.saveKind === "ok" || stored.saveKind === "error") return;
  try {
    const response = await fetch(`${CLIPPER_SERVER}/api/jobs/${stored.jobId}`, { signal: AbortSignal.timeout(800) });
    if (!response.ok) return;
    const job = await response.json();
    if (job.status !== "running") return;
    const text = job.progress_text || job.clips?.[0]?.message || "Downloading…";
    paintProgress(job.progress ?? 0, text);
    setStatus(text, "");
  } catch {
    /* server may be restarting */
  }
}

restoreSettings().then(loadState);
setInterval(refreshServerDot, 2000);
setInterval(watchRunningJob, 400);
