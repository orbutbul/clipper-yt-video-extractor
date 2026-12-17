const ext = globalThis.browser ?? globalThis.chrome;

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

async function recordSave(entry) {
  const stored = await ext.storage.local.get(["recentSaves", "recentFolders"]);
  const saves = [entry, ...(stored.recentSaves || [])].slice(0, 3);
  const folder = String(entry.folder || "").trim();
  const folders = folder
    ? [folder, ...(stored.recentFolders || []).filter((item) => item !== folder)].slice(0, 3)
    : stored.recentFolders || [];
  await ext.storage.local.set({ recentSaves: saves, recentFolders: folders });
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

async function ownedJob(id) {
  const stored = await ext.storage.local.get("jobId");
  return stored.jobId === id;
}

async function pollJob(id) {
  for (;;) {
    if (!(await ownedJob(id))) return { ok: true, replaced: true };
    let job;
    try {
      job = await nativeHost("job", { id });
    } catch (error) {
      const message = failureText(error);
      await ext.storage.local.set({ saveStatus: message, saveKind: "error", saveProgress: null, saveProgressText: "" });
      return { error: message };
    }
    if (!(await ownedJob(id))) return { ok: true, replaced: true };
    const saved = job.clips?.[0];
    if (job.status === "running") {
      await ext.storage.local.set({
        saveStatus: job.progress_text || saved?.message || "Saving…",
        saveKind: "",
        saveProgress: job.progress ?? null,
        saveProgressText: job.progress_text || saved?.message || "Saving…",
      });
      await new Promise((resolve) => setTimeout(resolve, 400));
      continue;
    }
    if (saved?.state === "done") {
      const pending = (await ext.storage.local.get("pendingSave")).pendingSave;
      if (pending) await recordSave({ ...pending, path: saved.path, folder: pending.folder });
      await ext.storage.local.set({
        saveStatus: saved.message,
        saveKind: "ok",
        pendingSave: null,
        saveProgress: 100,
        saveProgressText: saved.message,
      });
      return { ok: true, message: saved.message };
    }
    const message = saved?.message || job.error || "The clip wasn't saved.";
    await ext.storage.local.set({ saveStatus: message, saveKind: "error", saveProgress: null, saveProgressText: "" });
    return { ok: false, error: message };
  }
}

async function saveClip(clip) {
  await ext.storage.local.set({
    saveStatus: "Starting download…",
    saveKind: "",
    saveProgress: 0,
    saveProgressText: "Starting download…",
  });
  const payload = await nativeHost("save", {
    clip: {
      url: clip.url,
      format: clip.format,
      quality: clip.quality,
      folder: clip.folder,
      name_conflict: clip.name_conflict || "ask",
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
    pendingSave: {
      name: clip.name || clip.videoTitle || "Untitled",
      videoTitle: clip.videoTitle || "",
      start: clip.start,
      end: clip.end,
      folder: clip.folder,
    },
  });
  return pollJob(payload.id);
}

async function resume() {
  const stored = await ext.storage.local.get(["jobId", "saveKind"]);
  if (!stored.jobId || stored.saveKind === "ok" || stored.saveKind === "error") return { ok: true };
  return pollJob(stored.jobId);
}

ext.runtime.onMessage.addListener((message, sender) => {
  if (message?.type === "marks") {
    updateBadge(message, sender);
    return;
  }
  if (message?.type === "browse") {
    return browseFolder(message.folder).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "exists") {
    return fileExists(message).catch((error) => ({ error: failureText(error) }));
  }
  if (message?.type === "save") {
    return saveClip(message.clip).catch(async (error) => {
      const text = failureText(error);
      await ext.storage.local.set({ saveStatus: text, saveKind: "error" });
      return { error: text };
    });
  }
  if (message?.type === "resume") return resume();
  if (message?.type === "server") {
    return serverControl(message.action).catch((error) => ({ ok: false, error: failureText(error) }));
  }
});

async function serverControl(action) {
  if (action === "status" || action === "on") {
    const ready = await helperReady();
    return { ok: ready, ready, running: ready };
  }
  if (action === "refresh" || action === "off") {
    await ext.storage.local.set({
      jobId: "",
      saveKind: "",
      saveStatus: action === "refresh" ? "Stopped the download." : "",
      saveProgress: null,
      saveProgressText: "",
      pendingSave: null,
    });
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

try {
  ext.action.setPopup({ popup: "popup.html" });
} catch {
  // Firefox attaches the toolbar menu from the manifest.
}
