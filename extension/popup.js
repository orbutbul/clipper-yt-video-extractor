const ext = globalThis.browser ?? globalThis.chrome;

const titleEl = document.querySelector("#title");
const marksEl = document.querySelector("#marks");
const nameEl = document.querySelector("#name");
const statusEl = document.querySelector("#status");
const saveButton = document.querySelector("#save");
const folderEl = document.querySelector("#folder");
const formatEl = document.querySelector("#format");

let current = null;
let tabId = null;

function setStatus(text, kind) {
  statusEl.textContent = text || "";
  statusEl.className = kind || "";
}

function fillFormatSelect(preferred) {
  formatEl.replaceChildren();
  for (const [value, label] of Object.entries(CLIPPER_FORMAT_LABELS)) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    formatEl.append(option);
  }
  formatEl.value = Object.hasOwn(CLIPPER_FORMAT_LABELS, preferred) ? preferred : "mp4";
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

function persistFolder(path) {
  const folder = String(path || "").trim();
  folderEl.value = folder;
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
  ext.storage.local.set({ format: formatEl.value });
});

saveButton.addEventListener("click", async () => {
  if (!current?.url || !clipSaveAllowed(current.inTime, current.outTime)) return;
  saveButton.disabled = true;
  rememberStatus("Saving…", "");
  try {
    const stored = await ext.storage.local.get(["quality", "downloadMode", "padBefore", "padAfter"]);
    const format = formatEl.value || "mp4";
    const padded = applyPadding(current.inTime, current.outTime, stored.padBefore, stored.padAfter);
    const result = await ext.runtime.sendMessage({
      type: "save",
      clip: {
        url: current.url,
        format,
        quality: stored.quality || defaultQuality(format),
        folder: folderEl.value.trim(),
        name: nameEl.value.trim(),
        videoTitle: current.title || "",
        start: formatTime(padded.start),
        end: formatTime(padded.end),
        pad_before: 0,
        pad_after: 0,
        name_conflict: "number",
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
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "clipName", "saveStatus", "saveKind"]);
  const format = stored.format && CLIPPER_FORMAT_LABELS[stored.format] ? stored.format : "mp4";
  fillFormatSelect(format);
  folderEl.value = stored.customFolder || stored.folder || "";
  nameEl.value = stored.clipName || "";
  if (stored.saveStatus) setStatus(stored.saveStatus, stored.saveKind || "");
  await loadState();
  await showSavedJob();
}

restore();
