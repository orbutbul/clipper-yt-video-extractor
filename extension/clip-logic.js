function chosenMarkTime(pointer, currentTime) {
  if (pointer && pointer.over && pointer.time != null && Number.isFinite(pointer.time)) {
    return pointer.time;
  }
  return currentTime;
}

function clipSaveAllowed(inTime, outTime) {
  return inTime != null && outTime != null && Number.isFinite(inTime) && Number.isFinite(outTime) && outTime > inTime;
}

function youtubeVideoId(href) {
  try {
    const url = new URL(href);
    const host = url.hostname.replace(/^www\./i, "").toLowerCase();
    if (host === "youtu.be") {
      return url.pathname.split("/").filter(Boolean)[0] || "";
    }
    if (host !== "youtube.com" && !host.endsWith(".youtube.com")) return "";
    const parts = url.pathname.split("/").filter(Boolean);
    if (parts[0] === "shorts" || parts[0] === "embed" || parts[0] === "live" || parts[0] === "v") {
      return (parts[1] || "").split("&")[0];
    }
    return url.searchParams.get("v") || "";
  } catch {
    return "";
  }
}

function isYouTubeUrl(href) {
  try {
    const host = new URL(href).hostname.replace(/^www\./i, "").toLowerCase();
    return host === "youtu.be" || host === "youtube.com" || host.endsWith(".youtube.com");
  } catch {
    return false;
  }
}

function defaultQuality(format) {
  return "1080";
}

const CLIPPER_QUALITY = {
  mp4: [["1080", "1080p"], ["720", "720p"], ["480", "480p"], ["best", "Best available"]],
};

const CLIPPER_PRESETS = {
  mp4: "C:\\Users\\Or\\Downloads\\Clips",
};

const CLIPPER_FORMAT_LABELS = {
  mp4: "MP4 video",
};

const CLIPPER_DOWNLOAD_MODES = [
  ["auto", "Auto"],
  ["native", "Full video"],
  ["hls", "HLS clip"],
];

function downloadModeLabel(mode) {
  const match = CLIPPER_DOWNLOAD_MODES.find(([value]) => value === mode);
  return match ? match[1] : "Auto";
}

function fillDownloadModeSelect(select, preferred) {
  select.replaceChildren();
  for (const [value, label] of CLIPPER_DOWNLOAD_MODES) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }
  const chosen = CLIPPER_DOWNLOAD_MODES.some(([value]) => value === preferred) ? preferred : "auto";
  select.value = chosen;
}

function fillQualitySelect(select, format, preferred) {
  const options = CLIPPER_QUALITY[format] || CLIPPER_QUALITY.mp4;
  select.replaceChildren();
  for (const [value, label] of options) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }
  if (options.some(([value]) => value === preferred)) select.value = preferred;
}

function qualityLabel(format, quality) {
  const match = (CLIPPER_QUALITY[format] || []).find(([value]) => value === quality);
  return match ? match[1] : quality;
}

function shortFolder(path) {
  const parts = String(path || "").split(/[/\\]/).filter(Boolean);
  return parts.slice(-2).join("\\") || path;
}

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

function applyPadding(startSeconds, endSeconds, padBefore, padAfter) {
  const pre = Math.max(0, Number(padBefore) || 0);
  const post = Math.max(0, Number(padAfter) || 0);
  const start = startSeconds == null ? null : Math.max(0, startSeconds - pre);
  const end = endSeconds == null ? null : endSeconds + post;
  return { start, end };
}

function paintServerDot(dot, running) {
  if (!dot) return;
  dot.classList.toggle("on", !!running);
  dot.classList.toggle("off", !running);
  dot.setAttribute("aria-label", running ? "on" : "off");
  const label = dot.closest(".server-chip")?.querySelector(".server-chip-state");
  if (label) label.textContent = running ? "on" : "off";
}

async function probeClipperServer() {
  const ext = globalThis.browser ?? globalThis.chrome;
  if (!ext?.runtime?.sendMessage) return false;
  try {
    const result = await ext.runtime.sendMessage({ type: "server", action: "status" });
    return !!(result && result.ok);
  } catch {
    return false;
  }
}
