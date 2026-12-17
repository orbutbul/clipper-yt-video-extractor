if (typeof importScripts === "function") {
  importScripts("clip-logic.js");
}

const ext = globalThis.browser ?? globalThis.chrome;

let savedWatch = null;

function cleanTitle(title) {
  return String(title || "")
    .replace(/^\(\d+\)\s*/, "")
    .replace(/\s[-–—]\s+YouTube(?:\s+Music)?$/i, "")
    .trim();
}

function watchFromTab(tab) {
  const href = tab?.url || "";
  if (!isYouTubeUrl(href)) return null;
  const videoId = youtubeVideoId(href);
  if (!videoId) return null;
  return {
    videoId,
    url: `https://www.youtube.com/watch?v=${videoId}`,
    title: cleanTitle(tab.title) || "YouTube video",
    tabId: tab.id,
  };
}

function commitWatch(watch) {
  if (!watch?.url || !watch.videoId) return;
  const prev = savedWatch;
  if (
    prev
    && prev.videoId === watch.videoId
    && prev.url === watch.url
    && prev.title === watch.title
    && prev.tabId === watch.tabId
  ) {
    if (watch.source) savedWatch = { ...prev, source: watch.source };
    return;
  }
  savedWatch = watch;
  ext.storage.local.set({ watch });
}

function rememberTab(tab) {
  const watch = watchFromTab(tab);
  if (!watch) return;
  const pageTitle = savedWatch?.source === "page"
    && savedWatch.videoId === watch.videoId
    && savedWatch.tabId === watch.tabId;
  if (pageTitle) {
    watch.title = savedWatch.title;
    watch.source = "page";
  } else {
    watch.source = "tab";
  }
  commitWatch(watch);
}

function rememberPage(message, tab) {
  if (!message?.url || !tab) return;
  const videoId = message.videoId || youtubeVideoId(message.url);
  if (!videoId) return;
  commitWatch({
    videoId,
    url: message.url,
    title: message.title || cleanTitle(tab.title) || "YouTube video",
    tabId: tab.id,
    source: "page",
  });
}

function updateBadge(message, sender) {
  if (!sender.tab) return;
  let text = "";
  if (message.inTime != null && message.outTime != null) text = "IO";
  else if (message.inTime != null) text = "I";
  else if (message.outTime != null) text = "O";
  ext.action.setBadgeText({ text, tabId: sender.tab.id });
  ext.action.setBadgeBackgroundColor({ color: "#5c4a32", tabId: sender.tab.id });
}

function withTimeout(promise, ms, message) {
  let timer;
  return Promise.race([
    Promise.resolve(promise).finally(() => clearTimeout(timer)),
    new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error(message)), ms);
    }),
  ]);
}

let nativeQueue = Promise.resolve();

function nativeTimeout(action) {
  if (action === "browse") return 120000;
  if (action === "save" || action === "off" || action === "refresh") return 20000;
  return 8000;
}

async function nativeHost(action, extra = {}) {
  const run = () =>
    withTimeout(
      ext.runtime.sendNativeMessage("com.clipper.host", { action, ...extra }),
      nativeTimeout(action),
      "The Clipper helper didn't answer. Reload the add-on, then try again.",
    );
  if (action === "browse" || action === "reveal") {
    const reply = await run();
    if (reply?.ok === false && reply.error) throw new Error(reply.error);
    return reply || { ok: false };
  }
  let finish;
  const turn = new Promise((resolve) => {
    finish = resolve;
  });
  const previous = nativeQueue;
  nativeQueue = turn;
  await previous.catch(() => {});
  try {
    const reply = await run();
    if (reply?.ok === false && reply.error) throw new Error(reply.error);
    return reply || { ok: false };
  } finally {
    finish();
  }
}

function failureText(error) {
  const text = String(error?.message || error || "");
  if (/Failed to fetch|NetworkError|native host|helper didn't answer/i.test(text)) {
    return "Reload Clipper in about:debugging, allow it to start programs, then try again.";
  }
  return text || "Something went wrong.";
}

async function helperReady() {
  try {
    const reply = await nativeHost("ping");
    return !!reply?.ok;
  } catch {
    return false;
  }
}

async function rememberFolder(path) {
  if (!path) return;
  await ext.storage.local.set({ folder: path, customFolder: path });
}

async function fileExists({ folder, name, format }) {
  const payload = await nativeHost("exists", { folder: folder || "", name: name || "", format: format || "mp4" });
  return { exists: !!payload.exists, path: payload.path || "" };
}

async function browseFolder(folder) {
  const payload = await nativeHost("browse", { folder: folder || "" });
  await rememberFolder(payload.path || "");
  return { path: payload.path || "" };
}

async function saveClip(clip) {
  const payload = await nativeHost("save", {
    clip: {
      url: clip.url,
      format: clip.format,
      quality: clip.quality,
      folder: clip.folder,
      name_conflict: clip.name_conflict || "number",
      pad_before: clip.pad_before || 0,
      pad_after: clip.pad_after || 0,
      download_mode: clip.download_mode || "auto",
      parts: [{ name: clip.name, start: clip.start, end: clip.end }],
    },
  });
  if (!payload?.id) throw new Error(payload?.error || "The clip didn't start.");
  await ext.storage.local.set({
    folder: clip.folder,
    customFolder: clip.folder,
    format: clip.format,
    quality: clip.quality,
    jobId: payload.id,
  });
  return { ok: true, id: payload.id, message: "Download started." };
}

ext.runtime.onMessage.addListener((message, sender) => {
  if (message?.type === "marks") {
    updateBadge(message, sender);
    rememberPage(message, sender.tab);
    return;
  }
  if (message?.type === "browse") {
    return browseFolder(message.folder).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "reveal") {
    return nativeHost("reveal", { path: message.path || "" }).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "exists") {
    return fileExists(message).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "save") {
    return saveClip(message.clip).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "job") {
    return nativeHost("job", { id: message.id || "" }).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "server") {
    return serverControl(message.action).catch((error) => ({ ok: false, error: failureText(error) }));
  }
});

async function serverControl(action) {
  if (action === "status") {
    return { ok: true, ready: true, running: true };
  }
  if (action === "on") {
    const ready = await helperReady();
    return { ok: ready, ready, running: ready };
  }
  if (action === "refresh" || action === "off") {
    await nativeHost(action === "refresh" ? "refresh" : "off");
    const ready = await helperReady();
    return { ok: ready, ready, running: ready };
  }
  const ready = await helperReady();
  return { ok: ready, ready, running: ready };
}

async function stopIfFirefoxClosed() {
  try {
    const windows = await ext.windows.getAll();
    if (windows.length) return;
  } catch {
    return;
  }
  try {
    await nativeHost("off");
  } catch {
    /* Firefox is going away */
  }
}

if (ext.windows?.onRemoved) {
  ext.windows.onRemoved.addListener(() => {
    stopIfFirefoxClosed();
  });
}

if (ext.tabs?.onActivated) {
  ext.tabs.onActivated.addListener(({ tabId }) => {
    ext.tabs.get(tabId).then(rememberTab).catch(() => {});
  });
}

if (ext.tabs?.onUpdated) {
  ext.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
    if (!tab.active) return;
    if (!changeInfo.url && !changeInfo.title) return;
    rememberTab(tab);
  });
}

ext.storage.local.get("watch").then((stored) => {
  if (!savedWatch && stored.watch?.url) savedWatch = stored.watch;
}).finally(() => {
  ext.tabs.query({ active: true, lastFocusedWindow: true }).then((tabs) => {
    if (tabs[0]) rememberTab(tabs[0]);
  }).catch(() => {});
});

try {
  ext.action.setPopup({ popup: "popup.html" });
} catch {
  // Firefox attaches the toolbar menu from the manifest.
}
