if (globalThis.__clipperContent) {
  /* already injected into this tab */
} else {
globalThis.__clipperContent = true;

const ext = globalThis.browser ?? globalThis.chrome;

let videoId = "";
let inTime = null;
let outTime = null;
let pointer = { over: false, time: null };
let toastTimer = 0;
let markKeys = { inKey: "i", outKey: "o" };

function loadMarkKeys() {
  ext.storage.local.get(["markInKey", "markOutKey"]).then((stored) => {
    markKeys = clipMarkKeys(stored);
  }).catch(() => {});
}

loadMarkKeys();
ext.storage.onChanged.addListener((changes, area) => {
  if (area !== "local") return;
  if (!changes.markInKey && !changes.markOutKey) return;
  markKeys = clipMarkKeys({
    markInKey: changes.markInKey?.newValue ?? markKeys.inKey,
    markOutKey: changes.markOutKey?.newValue ?? markKeys.outKey,
  });
});

function videoIdFromLocation() {
  return youtubeVideoId(location.href);
}

function watchUrl(id) {
  return `https://www.youtube.com/watch?v=${id}`;
}

function getVideo() {
  const player = document.querySelector("#movie_player");
  if (!player || player.classList.contains("ad-showing")) return null;
  return player.querySelector("video");
}

function parseClock(value) {
  const text = String(value || "").trim();
  const match = text.match(/^(?:(\d+):)?(\d+):(\d{2})(?:\.\d+)?$/);
  if (!match) return null;
  const hours = match[1] ? Number(match[1]) : 0;
  const minutes = Number(match[2]);
  const seconds = Number(match[3]);
  if (minutes >= 60 || seconds >= 60) return null;
  return hours * 3600 + minutes * 60 + seconds;
}

function timelineTime(clientX, target) {
  const element = target instanceof Element ? target : target?.parentElement;
  if (!element?.closest(".ytp-progress-bar-container, .ytp-progress-bar, .ytp-tooltip")) return null;
  const video = getVideo();
  if (!video || !Number.isFinite(video.duration) || video.duration <= 0) return null;
  const tooltip = document.querySelector(".ytp-tooltip-text");
  if (element.closest(".ytp-tooltip") && tooltip) {
    const parsed = parseClock(tooltip.textContent.split("\n")[0]);
    if (parsed != null) return parsed;
  }
  const bar = document.querySelector(".ytp-progress-bar");
  if (!bar) return null;
  const rect = bar.getBoundingClientRect();
  if (rect.width <= 0) return null;
  const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
  return ratio * video.duration;
}

function videoTitle() {
  return document.querySelector("h1.ytd-watch-metadata yt-formatted-string, h1.ytd-watch-metadata, #title h1")?.textContent?.trim()
    || document.title.replace(/ - YouTube$/, "");
}

function state() {
  return {
    videoId,
    url: videoId ? watchUrl(videoId) : "",
    title: videoTitle(),
    inTime,
    outTime,
  };
}

function publish() {
  const current = state();
  const store = ext.storage.session ?? ext.storage.local;
  Promise.resolve(store.set({ clipper: current })).catch(() => {});
  Promise.resolve(ext.runtime.sendMessage({ type: "marks", ...current })).catch(() => {});
  paint();
}

function showToast(text) {
  const player = document.querySelector("#movie_player");
  if (!player) return;
  let toast = player.querySelector(".clipper-toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.className = "clipper-toast";
    player.appendChild(toast);
  }
  toast.textContent = text;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.hidden = true;
  }, 1600);
}

function progressBar() {
  const player = document.querySelector("#movie_player");
  return player?.querySelector(".ytp-progress-bar") || document.querySelector(".ytp-progress-bar");
}

function paint() {
  const player = document.querySelector("#movie_player");
  const bar = progressBar();
  const video = getVideo();
  const marked = inTime != null || outTime != null;
  if (player) player.classList.toggle("clipper-has-marks", marked);
  if (!player || !bar || !video || !Number.isFinite(video.duration) || video.duration <= 0) return;
  if (getComputedStyle(bar).position === "static") bar.style.position = "relative";
  let layer = bar.querySelector(":scope > .clipper-layer");
  if (!layer) {
    layer = document.createElement("div");
    layer.className = "clipper-layer";
    bar.appendChild(layer);
  }
  const percent = (time) => `${(time / video.duration) * 100}%`;
  const range = inTime != null && outTime != null && outTime > inTime;
  layer.replaceChildren();
  if (range) {
    const band = document.createElement("div");
    band.className = "clipper-range";
    band.style.left = percent(inTime);
    band.style.width = `${((outTime - inTime) / video.duration) * 100}%`;
    layer.appendChild(band);
  }
  for (const [time, kind] of [[inTime, "in"], [outTime, "out"]]) {
    if (time == null) continue;
    const mark = document.createElement("div");
    mark.className = `clipper-mark ${kind}`;
    mark.style.left = percent(time);
    layer.appendChild(mark);
  }
}

function mark(kind) {
  const id = videoIdFromLocation();
  if (!id) {
    showToast("Open a video first");
    return;
  }
  if (id !== videoId) syncVideo(true);
  const video = getVideo();
  if (!video) {
    showToast("Wait until the video is playing");
    return;
  }
  const time = chosenMarkTime(pointer, video.currentTime);
  if (!Number.isFinite(time)) return;
  if (kind === "in") inTime = time;
  else outTime = time;
  publish();
}

function typingTarget(target) {
  const element = target instanceof Element ? target : target?.parentElement;
  if (!element) return false;
  const field = element.closest("input, textarea, select, [contenteditable='true'], [contenteditable='']");
  return Boolean(field);
}

function syncVideo(force) {
  const id = videoIdFromLocation();
  if (!force && id === videoId) return;
  videoId = id;
  inTime = null;
  outTime = null;
  pointer = { over: false, time: null };
  const old = document.querySelector(".clipper-layer");
  if (old) old.remove();
  document.querySelector("#movie_player")?.classList.remove("clipper-has-marks");
  publish();
}

document.addEventListener("mousemove", (event) => {
  const time = timelineTime(event.clientX, event.target);
  pointer = { over: time != null, time };
  if (inTime != null || outTime != null) paint();
}, true);

document.addEventListener("keydown", (event) => {
  if (event.repeat || event.metaKey) return;
  const inMatch = clipEventMatchesChord(event, markKeys.inKey);
  const outMatch = clipEventMatchesChord(event, markKeys.outKey);
  if (!inMatch && !outMatch) return;
  if (typingTarget(event.target)) return;
  if (!videoIdFromLocation()) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  mark(inMatch ? "in" : "out");
}, true);

document.addEventListener("yt-navigate-finish", () => syncVideo(false));

ext.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type === "get") {
    syncVideo(false);
    sendResponse(state());
    return;
  }
  if (message.type === "clear") {
    inTime = null;
    outTime = null;
    publish();
    showToast("Marks cleared");
    sendResponse(state());
  }
});

const barWatch = new MutationObserver((records) => {
  if (inTime == null && outTime == null) return;
  const ours = records.every((record) => {
    const node = record.target instanceof Element ? record.target : record.target.parentElement;
    return !!node?.closest(".clipper-layer");
  });
  if (!ours) paint();
});
barWatch.observe(document.documentElement, { childList: true, subtree: true });

syncVideo(true);
setInterval(() => {
  syncVideo(false);
  if (inTime != null || outTime != null) paint();
}, 1000);
}
