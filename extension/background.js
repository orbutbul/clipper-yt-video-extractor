if (typeof importScripts === "function") {
  importScripts("clip-logic.js");
}

const ext = globalThis.browser ?? globalThis.chrome;
const AGENT = "http://127.0.0.1:8734";
const SESSION_KEYS = ["watch", "agentToken", "defaults", "marks"];
let agentToken = "";
let savedWatch = null;
let cachedDefaults = null;
let savedMarks = null;
let restorePromise = null;

function sessionStore() {
  return ext.storage.session || null;
}

async function writeSession(values) {
  const store = sessionStore();
  if (!store) return;
  await store.set(values);
}

async function removeSession(keys) {
  const store = sessionStore();
  if (!store) return;
  await store.remove(keys);
}

async function restoreWorker() {
  const store = sessionStore();
  const stored = store ? await store.get(SESSION_KEYS) : {};
  if (stored.watch?.url) savedWatch = stored.watch;
  if (stored.agentToken) agentToken = String(stored.agentToken);
  if (stored.defaults?.folder) cachedDefaults = stored.defaults;
  if (stored.marks?.videoId) savedMarks = stored.marks;
  if (!savedWatch?.url) {
    const local = await ext.storage.local.get("watch");
    if (local.watch?.url) savedWatch = local.watch;
  }
}

function readyWorker() {
  if (!restorePromise) {
    restorePromise = restoreWorker().catch(() => {});
  }
  return restorePromise;
}

async function loadAgentToken() {
  if (agentToken) return agentToken;
  const payload = await nativeHost("token");
  if (!payload?.ok || !payload.token) {
    throw new Error(payload?.error || "Clipper isn't running on this computer. Start it, then save again.");
  }
  agentToken = payload.token;
  await writeSession({ agentToken });
  return agentToken;
}

async function clearAgentToken() {
  agentToken = "";
  await removeSession("agentToken");
}

async function agentRequest(path, payload, timeoutMs = 8000, retried = false) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers = {};
    if (payload) headers["Content-Type"] = "application/json";
    if (path !== "/health") headers["X-Clipper-Token"] = await loadAgentToken();
    const response = await fetch(AGENT + path, {
      method: payload ? "POST" : "GET",
      headers: Object.keys(headers).length ? headers : undefined,
      body: payload ? JSON.stringify(payload) : undefined,
      signal: controller.signal,
    });
    const data = await response.json();
    if (response.status === 401 && !retried) {
      await clearAgentToken();
      return agentRequest(path, payload, timeoutMs, true);
    }
    if (!response.ok || data?.ok === false) {
      const error = new Error(data?.error || "The clip didn't start.");
      error.code = data?.code || "";
      error.takenName = data?.name || "";
      error.jobId = data?.id || "";
      throw error;
    }
    return data;
  } catch (error) {
    if (error?.name === "AbortError") {
      throw new Error("Clipper did not answer. Start it, then save again.");
    }
    if (/fetch|NetworkError|Failed to fetch|aborted/i.test(String(error?.message || error))) {
      throw new Error("Clipper isn't running on this computer. Start it, then save again.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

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

async function commitWatch(watch) {
  if (!watch?.url || !watch.videoId) return;
  const prev = savedWatch;
  if (
    prev
    && prev.videoId === watch.videoId
    && prev.url === watch.url
    && prev.title === watch.title
    && prev.tabId === watch.tabId
  ) {
    if (watch.source) {
      savedWatch = { ...prev, source: watch.source };
      await writeSession({ watch: savedWatch });
      await ext.storage.local.set({ watch: savedWatch });
    }
    return;
  }
  savedWatch = watch;
  await ext.storage.local.set({ watch });
  await writeSession({ watch });
}

async function commitMarks(message, tab) {
  if (!tab || !message?.videoId) return;
  savedMarks = {
    videoId: message.videoId,
    url: message.url || "",
    title: message.title || "",
    tabId: tab.id,
    inTime: message.inTime ?? null,
    outTime: message.outTime ?? null,
  };
  await writeSession({ marks: savedMarks });
}

async function rememberTab(tab) {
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
  await commitWatch(watch);
}

async function rememberPage(message, tab) {
  if (!message?.url || !tab) return;
  const videoId = message.videoId || youtubeVideoId(message.url);
  if (!videoId) return;
  await commitWatch({
    videoId,
    url: message.url,
    title: message.title || cleanTitle(tab.title) || "YouTube video",
    tabId: tab.id,
    source: "page",
  });
  await commitMarks({ ...message, videoId }, tab);
}

function updateBadge(message, sender) {
  if (!sender.tab) return;
  let text = "";
  if (message.inTime != null && message.outTime != null) text = "IO";
  else if (message.inTime != null) text = "I";
  else if (message.outTime != null) text = "O";
  ext.action.setBadgeText({ text, tabId: sender.tab.id });
  ext.action.setBadgeBackgroundColor({ color: "#1c2633", tabId: sender.tab.id });
}

function restoreBadge() {
  if (savedMarks?.tabId == null) return;
  updateBadge(savedMarks, { tab: { id: savedMarks.tabId } });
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

function nativeDisconnect(error) {
  const text = String(error?.message || error || "");
  return /Failed to fetch|NetworkError|native host|disconnected|No such native|helper didn't answer/i.test(text);
}

async function nativeHost(action, extra = {}) {
  const once = () =>
    withTimeout(
      ext.runtime.sendNativeMessage("com.clipper.host", { action, ...extra }),
      nativeTimeout(action),
      "The Clipper helper didn't answer. Reload the add-on, then try again.",
    );
  const run = async () => {
    try {
      return await once();
    } catch (error) {
      // Save already starts the download. A second try would open another window.
      if (action === "save" || !nativeDisconnect(error)) throw error;
      await new Promise((resolve) => setTimeout(resolve, 400));
      return await once();
    }
  };
  if (action === "browse" || action === "reveal" || action === "job") {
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
    return clipperReloadHint();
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

function parentFolder(filePath) {
  const text = String(filePath || "").replace(/[\\/]+$/, "");
  const cut = Math.max(text.lastIndexOf("\\"), text.lastIndexOf("/"));
  return cut > 0 ? text.slice(0, cut) : "";
}

async function rememberDefaults(value) {
  cachedDefaults = value;
  if (value?.folder) await writeSession({ defaults: value });
  return value;
}

async function readDefaults() {
  if (cachedDefaults?.folder) return cachedDefaults;
  try {
    const data = await agentRequest("/defaults");
    if (data?.folder) {
      return rememberDefaults({
        ok: true,
        folder: data.folder,
        format: data.format || "mp4",
        quality: data.quality || "best",
      });
    }
  } catch {
    /* The helper may not expose /defaults. */
  }
  try {
    const probe = await nativeHost("exists", { folder: "", name: "clip", format: "mp4" });
    const folder = parentFolder(probe?.path);
    if (folder) {
      return rememberDefaults({ ok: true, folder, format: "mp4", quality: "best" });
    }
  } catch {
    /* Empty folder is rejected until a path is known. */
  }
  return { ok: false, error: "Clipper isn't running on this computer." };
}

async function fileExists({ folder, name, format }) {
  let target = String(folder || "").trim();
  if (!target) {
    const defaults = await readDefaults();
    target = defaults.folder || "";
  }
  const payload = await nativeHost("exists", { folder: target, name: name || "", format: format || "mp4" });
  const path = payload.path || "";
  if (!folder && path) {
    const discovered = parentFolder(path);
    if (discovered) {
      await rememberDefaults({ ok: true, folder: discovered, format: "mp4", quality: "best" });
    }
  }
  return { exists: !!payload.exists, path };
}

async function browseFolder(folder) {
  const payload = await nativeHost("browse", { folder: folder || "" });
  await rememberFolder(payload.path || "");
  return { path: payload.path || "" };
}

async function saveClip(clip) {
  const payload = await agentRequest("/save", {
    clip: {
      url: clip.url,
      format: clip.format,
      quality: clip.quality,
      folder: clip.folder,
      videoTitle: clip.videoTitle || "",
      name_conflict: "stop",
      pad_before: clip.pad_before || 0,
      pad_after: clip.pad_after || 0,
      download_mode: clip.download_mode || "auto",
      parts: [{ name: clip.name, start: clip.start, end: clip.end }],
    },
  }, 2000);
  if (!payload?.id) throw new Error(payload?.error || "The clip didn't start.");
  await ext.storage.local.set({
    folder: clip.folder,
    customFolder: clip.folder,
    format: clip.format,
    quality: clip.quality,
  });
  return { ok: true, id: payload.id, queued: payload.queued || 1, message: "Sent to Clipper" };
}

async function renameSave(id, name) {
  const payload = await agentRequest("/save/name", { id, name });
  if (!payload?.ok) throw new Error(payload?.error || "Clipper did not take that name.");
  return { ok: true, id: payload.id, name: payload.name, message: "Sent to Clipper" };
}

async function cancelSave(id) {
  await agentRequest("/save/cancel", { id });
  return { ok: true };
}

async function handleRuntimeMessage(message, sender) {
  if (message?.type === "marks") {
    updateBadge(message, sender);
    await rememberPage(message, sender.tab);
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
    return saveClip(message.clip).catch((error) => ({
      error: error?.message || "Clipper did not answer. Start it, then save again.",
      code: error?.code || "",
      name: error?.takenName || "",
      id: error?.jobId || "",
    }));
  }
  if (message?.type === "save-name") {
    return renameSave(message.id, message.name).catch((error) => ({
      error: error?.message || "Clipper did not take that name.",
      code: error?.code || "",
      name: error?.takenName || "",
      id: error?.jobId || message.id || "",
    }));
  }
  if (message?.type === "save-cancel") {
    return cancelSave(message.id).catch((error) => ({
      error: error?.message || "Clipper did not answer. Start it, then save again.",
    }));
  }
  if (message?.type === "job") {
    const id = encodeURIComponent(message.id || "");
    return agentRequest(`/job?id=${id}`).catch((error) => ({ error: error?.message || "The clip wasn't saved." }));
  }
  if (message?.type === "defaults") {
    return readDefaults();
  }
  if (message?.type === "server") {
    return serverControl(message.action).catch((error) => ({ ok: false, error: failureText(error) }));
  }
}

ext.runtime.onMessage.addListener((message, sender) => {
  return readyWorker().then(() => handleRuntimeMessage(message, sender));
});

async function agentAlive() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1500);
  try {
    const response = await fetch(AGENT + "/health", { signal: controller.signal });
    const data = await response.json();
    return !!(response.ok && data?.ok);
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function serverControl(action) {
  if (action === "status") {
    const ready = await agentAlive();
    return { ok: ready, ready, running: ready };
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

async function stopIfBrowserClosed() {
  try {
    const windows = await ext.windows.getAll();
    if (windows.length) return;
  } catch {
    return;
  }
  try {
    await nativeHost("off");
  } catch {
    /* The browser is going away */
  }
}

if (ext.windows?.onRemoved) {
  ext.windows.onRemoved.addListener(() => {
    readyWorker().then(() => stopIfBrowserClosed()).catch(() => {});
  });
}

if (ext.tabs?.onActivated) {
  ext.tabs.onActivated.addListener(({ tabId }) => {
    readyWorker()
      .then(() => ext.tabs.get(tabId))
      .then(rememberTab)
      .catch(() => {});
  });
}

if (ext.tabs?.onUpdated) {
  ext.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
    if (!tab.active) return;
    if (!changeInfo.url && !changeInfo.title) return;
    readyWorker().then(() => rememberTab(tab)).catch(() => {});
  });
}

readyWorker()
  .then(() => {
    restoreBadge();
    return ext.tabs.query({ active: true, lastFocusedWindow: true });
  })
  .then((tabs) => {
    if (tabs[0]) return rememberTab(tabs[0]);
  })
  .catch(() => {});

try {
  ext.action.setPopup({ popup: "popup.html" });
} catch {
  // Firefox attaches the toolbar menu from the manifest.
}
