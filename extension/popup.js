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
  let tabState = null;
  if (tabId != null) {
    try {
      tabState = await readTabState(tabId);
      if (tabState?.url && youtubeVideoId(tabState.url) === watch.videoId) {
        inTime = tabState.inTime ?? null;
        outTime = tabState.outTime ?? null;
        if (tabState.title) title = tabState.title;
      } else {
        tabState = null;
      }
    } catch {
      tabState = null;
    }
  }
  if (!tabState) {
    const session = ext.storage.session;
    const storedMarks = session ? (await session.get("marks")).marks : null;
    if (storedMarks?.videoId === watch.videoId) {
      inTime = storedMarks.inTime ?? null;
      outTime = storedMarks.outTime ?? null;
      if (storedMarks.title) title = storedMarks.title;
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

saveButton.addEventListener("click", async () => {
  if (!current?.url || !clipSaveAllowed(current.inTime, current.outTime)) return;
  saveButton.disabled = true;
  rememberStatus("Sending…", "");
  try {
    const stored = await ext.storage.local.get(["downloadMode", "padBefore", "padAfter"]);
    const choice = parseClipChoice(formatEl.value);
    const format = choice.format;
    const folder = clipSaveFolder(folderEl.value);
    let name = nameEl.value.trim() || String(current.title || "").trim() || "Clip";
    const padded = applyPadding(current.inTime, current.outTime, stored.padBefore, stored.padAfter);
    let result = await ext.runtime.sendMessage({
      type: "save",
      clip: {
        url: current.url,
        format,
        quality: choice.quality,
        folder,
        name,
        videoTitle: current.title || "",
        start: formatTime(padded.start),
        end: formatTime(padded.end),
        pad_before: 0,
        pad_after: 0,
        download_mode: stored.downloadMode || "auto",
      },
    });
    while (result?.code === "name_taken" && result?.id) {
      const next = window.prompt(result.error || "That name is already used. Choose a different name.", name);
      if (next == null) {
        await ext.runtime.sendMessage({ type: "save-cancel", id: result.id });
        rememberStatus("The clip wasn't saved.", "");
        return;
      }
      name = next.trim();
      if (!name) {
        rememberStatus("Enter a name for the clip.", "error");
        continue;
      }
      nameEl.value = name;
      ext.storage.local.set({ clipName: name });
      rememberStatus("Sending…", "");
      result = await ext.runtime.sendMessage({ type: "save-name", id: result.id, name });
      if (result?.code === "name_taken") result = { ...result, id: result.id };
    }
    if (result?.error) rememberStatus(result.error, "error");
    else rememberStatus(result?.message || "Sent to Clipper", "ok");
  } catch (error) {
    rememberStatus(error.message || "Clipper did not answer. Start it, then save again.", "error");
  } finally {
    saveButton.disabled = !clipSaveAllowed(current?.inTime, current?.outTime);
  }
});

ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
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

async function restore() {
  const stored = await ext.storage.local.get(["folder", "customFolder", "format", "quality", "clipName", "markInKey", "markOutKey"]);
  defaultFolder = CLIPPER_DEFAULT_FOLDER;
  markKeys = clipMarkKeys(stored);
  const format = stored.format && CLIPPER_FORMAT_LABELS[stored.format] ? stored.format : "mp4";
  fillFormatSelect(formatEl, format, stored.quality || defaultQuality(format));
  folderEl.value = clipDisplayFolder(stored.customFolder || stored.folder);
  nameEl.value = stored.clipName || "";
  await loadState();
  await refreshAlive();
}

restore();
setInterval(() => {
  void refreshAlive();
}, 1000);
