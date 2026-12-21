const ext = globalThis.browser ?? globalThis.chrome;

const titleEl = document.querySelector("#title");
const marksEl = document.querySelector("#marks");
const nameEl = document.querySelector("#name");
const statusEl = document.querySelector("#status");
const saveButton = document.querySelector("#save");
const folderEl = document.querySelector("#folder");
const formatEl = document.querySelector("#format");
const settingsButton = document.querySelector("#settings");
const aliveDot = document.querySelector("#alive-dot");

let current = null;
let tabId = null;
let defaultFolder = "";
let markKeys = { inKey: "i", outKey: "o" };

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

function render(state) {
  current = state;
  if (!state?.url) {
    titleEl.textContent = "Open a YouTube video";
    marksEl.textContent = markHint();
    saveButton.disabled = true;
    return;
  }
  titleEl.textContent = state.title || "YouTube video";
  const start = formatTime(state.inTime);
  const end = formatTime(state.outTime);
  if (start && end) marksEl.textContent = `${start} to ${end}`;
  else if (start) marksEl.textContent = markKeys.outKey ? `In ${start}. Press ${clipKeyLabel(markKeys.outKey)} for the end.` : `In ${start}. Set an out point key in settings.`;
  else if (end) marksEl.textContent = markKeys.inKey ? `Out ${end}. Press ${clipKeyLabel(markKeys.inKey)} for the start.` : `Out ${end}. Set an in point key in settings.`;
  else marksEl.textContent = markHint();
  saveButton.disabled = !clipSaveAllowed(state.inTime, state.outTime);
  if (state.inTime != null && state.outTime != null && !clipSaveAllowed(state.inTime, state.outTime)) {
    setStatus("The end has to come after the start.", "error");
  }
}

async function readTabState(id) {
  try {
    return await ext.tabs.sendMessage(id, { type: "get" });
  } catch {
    if (!ext.scripting?.executeScript) return null;
    await ext.scripting.executeScript({
      target: { tabId: id },
      files: ["clip-logic.js", "content.js"],
    });
    return await ext.tabs.sendMessage(id, { type: "get" });
  }
}

async function loadState() {
  const stored = await ext.storage.local.get("watch");
  const watch = stored.watch;
  tabId = watch?.tabId ?? null;
  if (!watch?.url) {
    render(null);
    if (!statusEl.textContent) setStatus("Open a YouTube video, then open this menu.", "");
    return;
  }
  let inTime = null;
  let outTime = null;
  let title = watch.title;
  if (tabId != null) {
    try {
      const state = await readTabState(tabId);
      if (state?.url && youtubeVideoId(state.url) === watch.videoId) {
        inTime = state.inTime ?? null;
        outTime = state.outTime ?? null;
        if (state.title) title = state.title;
      }
    } catch {
      /* Title still comes from the last YouTube tab. */
    }
  }
  render({ url: watch.url, title, inTime, outTime });
}

function markHint() {
  if (markKeys.inKey && markKeys.outKey) {
    return `Hover the timeline, then press ${clipKeyLabel(markKeys.inKey)} or ${clipKeyLabel(markKeys.outKey)}. Off the timeline, they use the current time.`;
  }
  if (markKeys.inKey) return `Press ${clipKeyLabel(markKeys.inKey)} for the start. Set an out point key in settings.`;
  if (markKeys.outKey) return `Press ${clipKeyLabel(markKeys.outKey)} for the end. Set an in point key in settings.`;
  return "Set the in and out keys in settings.";
}

function persistFolder(path) {
  const folder = clipSaveFolder(path);
  folderEl.value = clipDisplayFolder(folder);
  ext.storage.local.set({ folder, customFolder: folder });
}

function rememberStatus(text, kind) {
  setStatus(text, kind);
  ext.storage.local.set({ saveStatus: text || "", saveKind: kind || "" });
}

nameEl.addEventListener("input", () => {
  ext.storage.local.set({ clipName: nameEl.value });
});

folderEl.addEventListener("change", () => persistFolder(folderEl.value));
folderEl.addEventListener("blur", () => persistFolder(folderEl.value));

formatEl.addEventListener("change", () => {
  const choice = parseClipChoice(formatEl.value);
  ext.storage.local.set({ format: choice.format, quality: choice.quality });
});

settingsButton.addEventListener("click", () => {
  ext.runtime.openOptionsPage();
});

function paintAlive(running) {
  paintServerDot(aliveDot, running);
  const text = running ? "Clipper is running" : "Clipper is not running";
  aliveDot.title = text;
  aliveDot.setAttribute("aria-label", text);
}

async function refreshAlive() {
  paintAlive(await probeClipperServer());
}

async function resolveSaveName(folder, format, requested, title, policy) {
  let name = String(requested || "").trim() || String(title || "").trim() || "Clip";
  while (true) {
    let taken = false;
    try {
      const check = await ext.runtime.sendMessage({ type: "exists", folder, name, format });
      if (check?.error) return { name, policy };
      taken = !!check?.exists;
    } catch {
      return { name, policy };
    }
    if (!taken) return { name, policy };
    if (policy === "stop") {
      alert(`A file named ${name} is already in that folder.`);
      return null;
    }
    const next = prompt(`A file named ${name} is already in that folder. Enter a new name.`, name);
    if (next == null) return null;
    name = next.trim();
    if (!name) {
      alert("Enter a name for the clip.");
    }
  }
}

saveButton.addEventListener("click", async () => {
  if (!current?.url || !clipSaveAllowed(current.inTime, current.outTime)) return;
  saveButton.disabled = true;
  rememberStatus("Saving…", "");
  try {
    const stored = await ext.storage.local.get(["downloadMode", "padBefore", "padAfter", "nameConflict"]);
    const choice = parseClipChoice(formatEl.value);
    const format = choice.format;
    const folder = clipSaveFolder(folderEl.value);
    const policy = stored.nameConflict === "stop" ? "stop" : "ask";
    const resolved = await resolveSaveName(folder, format, nameEl.value, current.title, policy);
    if (!resolved) {
      rememberStatus("The clip wasn't saved.", "");
      return;
    }
    if (resolved.name !== nameEl.value.trim()) {
      nameEl.value = resolved.name;
      ext.storage.local.set({ clipName: resolved.name });
    }
    const padded = applyPadding(current.inTime, current.outTime, stored.padBefore, stored.padAfter);
    const result = await ext.runtime.sendMessage({
      type: "save",
      clip: {
        url: current.url,
        format,
        quality: choice.quality,
        folder,
        name: resolved.name,
        videoTitle: current.title || "",
        start: formatTime(padded.start),
        end: formatTime(padded.end),
        pad_before: 0,
        pad_after: 0,
        name_conflict: resolved.policy,
        download_mode: stored.downloadMode || "auto",
      },
    });
    if (result?.error) rememberStatus(result.error, "error");
    else rememberStatus("Saving…", "");
  } catch (error) {
    rememberStatus(error.message || "The clip wasn't saved.", "error");
  } finally {
    saveButton.disabled = !clipSaveAllowed(current?.inTime, current?.outTime);
  }
});

ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (changes.saveStatus || changes.saveKind) {
    setStatus(changes.saveStatus?.newValue ?? statusEl.textContent, changes.saveKind?.newValue ?? statusEl.className);
  }
  if (changes.markInKey || changes.markOutKey) {
    markKeys = clipMarkKeys({
      markInKey: changes.markInKey?.newValue ?? markKeys.inKey,
      markOutKey: changes.markOutKey?.newValue ?? markKeys.outKey,
    });
    render(current);
  }
  if (!changes.watch?.newValue?.url) return;
  const watch = changes.watch.newValue;
  if (current?.url === watch.url) {
    render({ ...current, title: watch.title || current.title });
    return;
  }
  tabId = watch.tabId ?? null;
  render({ url: watch.url, title: watch.title, inTime: null, outTime: null });
  loadState();
});

function jobLine(job) {
  const clip = job?.clips?.[0];
  const busy = job?.status === "running" || ["queued", "downloading", "saving"].includes(clip?.state);
  if (busy) return { text: "Saving…", kind: "" };
  if (clip?.state === "done" || job?.status === "done") return { text: clip?.message || "Saved.", kind: "ok" };
  return { text: clip?.message || job?.error || "The clip wasn't saved.", kind: "error" };
}

async function showSavedJob() {
  const stored = await ext.storage.local.get("jobId");
  if (!stored.jobId) return;
  try {
    const job = await ext.runtime.sendMessage({ type: "job", id: stored.jobId });
    if (!job || job.error || job.ok === false) return;
    const line = jobLine(job);
    rememberStatus(line.text, line.kind);
  } catch {
    /* Keep the status saved from the last open. */
  }
}

async function restore() {
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "clipName", "saveStatus", "saveKind", "markInKey", "markOutKey"]);
  defaultFolder = CLIPPER_DEFAULT_FOLDER;
  markKeys = clipMarkKeys(stored);
  const format = stored.format && CLIPPER_FORMAT_LABELS[stored.format] ? stored.format : "mp4";
  fillFormatSelect(formatEl, format, stored.quality || defaultQuality(format));
  folderEl.value = clipDisplayFolder(stored.customFolder || stored.folder);
  nameEl.value = stored.clipName || "";
  if (stored.saveStatus) setStatus(stored.saveStatus, stored.saveKind || "");
  await loadState();
  await showSavedJob();
  await refreshAlive();
}

restore();
setInterval(() => {
  void refreshAlive();
}, 1000);
