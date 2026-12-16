const ext = globalThis.browser ?? globalThis.chrome;
const SERVER = "http://127.0.0.1:8765";

function updateBadge(message, sender) {
  if (!sender.tab) return;
  let text = "";
  if (message.inTime != null && message.outTime != null) text = "IO";
  else if (message.inTime != null) text = "I";
  else if (message.outTime != null) text = "O";
  ext.action.setBadgeText({ text, tabId: sender.tab.id });
  ext.action.setBadgeBackgroundColor({ color: "#5c4a32", tabId: sender.tab.id });
}

async function serverUp() {
  try {
    const health = await fetch(`${SERVER}/api/health`, { signal: AbortSignal.timeout(700) });
    return health.ok;
  } catch {
    return false;
  }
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

async function nativeHost(action) {
  const ms = action === "refresh" || action === "off" || action === "ensure" ? 40000 : 12000;
  return withTimeout(
    ext.runtime.sendNativeMessage("com.clipper.host", { action }),
    ms,
    "The Clipper helper didn't answer. Run scripts\\build-native-host.ps1 in this repo, then reload the add-on.",
  );
}

async function ensureServer() {
  if (await serverUp()) return;
  let reply;
  try {
    reply = await nativeHost("ensure");
  } catch (error) {
    throw new Error(error.message || "Reload Clipper in about:debugging, allow it to start programs, then try again.");
  }
  if (!reply?.ok) throw new Error(reply?.error || "Couldn't start Clipper.");
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline) {
    if (await serverUp()) return;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("Clipper didn't start.");
}

function failureText(error) {
  const text = String(error?.message || error || "");
  if (/Failed to fetch|NetworkError/i.test(text)) return "Clipper didn't start. Try again.";
  return text || "Something went wrong.";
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
  await ensureServer();
  const response = await fetch(`${SERVER}/api/exists`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folder: folder || "", name: name || "", format: format || "mp4" }),
  });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 404) return { exists: false };
  if (!response.ok) throw new Error(payload.error || "Couldn't check that name.");
  return payload;
}

async function browseFolder(folder) {
  await ensureServer();
  const response = await fetch(`${SERVER}/api/browse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folder: folder || "" }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Couldn't open the folder menu.");
  await rememberFolder(payload.path || "");
  return { path: payload.path || "" };
}

let following = null;

async function follow(id) {
  if (following) return following;
  following = pollJob(id).finally(() => {
    following = null;
  });
  return following;
}

async function pollJob(id) {
  for (;;) {
    const jobResponse = await fetch(`${SERVER}/api/jobs/${id}`);
    const job = await jobResponse.json().catch(() => ({}));
    if (!jobResponse.ok) {
      const message = job.error || "That download is no longer here.";
      await ext.storage.local.set({ saveStatus: message, saveKind: "error", saveProgress: null, saveProgressText: "" });
      return { error: message };
    }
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

async function saveClip(clip, attempt = 0) {
  await ext.storage.local.set({ saveStatus: attempt ? "YouTube blocked that. Trying again…" : "Saving…", saveKind: "" });
  await ensureServer();
  const response = await fetch(`${SERVER}/api/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      clips: [{
        url: clip.url,
        format: clip.format,
        quality: clip.quality,
        folder: clip.folder,
        name_conflict: clip.name_conflict || "ask",
        pad_before: clip.pad_before || 0,
        pad_after: clip.pad_after || 0,
        parts: [{ name: clip.name, start: clip.start, end: clip.end }],
      }],
    }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "The clip didn't start.");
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
  const result = await follow(payload.id);
  const failed = result?.error || "";
  if (/403|Forbidden|refused the file/i.test(failed) && attempt < 1) {
    await new Promise((resolve) => setTimeout(resolve, 2500));
    return saveClip(clip, attempt + 1);
  }
  return result;
}

async function resume() {
  const stored = await ext.storage.local.get(["jobId", "saveKind"]);
  if (!stored.jobId || stored.saveKind === "ok" || stored.saveKind === "error") return { ok: true };
  if (!(await serverUp())) return { ok: false };
  return follow(stored.jobId);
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
  if (action === "status") return { ok: true, running: await serverUp() };
  let reply;
  try {
    reply = await nativeHost(action === "on" ? "ensure" : action);
  } catch (error) {
    return { ok: false, error: error.message || "Reload Clipper in about:debugging, allow it to start programs, then try again." };
  }
  if (!reply?.ok) {
    return { ok: false, running: !!reply?.running, error: reply?.error || "Couldn't change the server." };
  }
  return { ok: true, running: !!reply?.running };
}

try {
  ext.action.setPopup({ popup: "popup.html" });
} catch {
  // Firefox attaches the toolbar menu from the manifest.
}
