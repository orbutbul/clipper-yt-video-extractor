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
  return "best";
}

const CLIPPER_QUALITY = {
  mp4: [["best", "Best available"], ["1080", "1080p"], ["720", "720p"], ["480", "480p"]],
  mp3: [["best", "Best available"], ["320", "320 kbps"], ["192", "192 kbps"], ["128", "128 kbps"]],
};

const CLIPPER_PRESETS = {
  mp4: "",
  mp3: "",
};

const CLIPPER_DEFAULT_FOLDER = "../clips/";

function clipIsDefaultFolder(value) {
  const folder = String(value || "").trim().replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
  return !folder || folder === "../clips" || folder === "c:/users/or/downloads/clips";
}

function clipSaveFolder(value) {
  if (clipIsDefaultFolder(value)) return "";
  return String(value || "").trim();
}

const CLIPPER_FORMAT_LABELS = {
  mp4: "MP4 video",
  mp3: "MP3 audio",
};

function clipChoiceValue(format, quality) {
  const kind = CLIPPER_FORMAT_LABELS[format] ? format : "mp4";
  const allowed = CLIPPER_QUALITY[kind] || CLIPPER_QUALITY.mp4;
  const chosen = allowed.some(([value]) => value === quality) ? quality : defaultQuality(kind);
  return `${kind}:${chosen}`;
}

function parseClipChoice(value) {
  const [format, quality] = String(value || "").split(":");
  const kind = CLIPPER_FORMAT_LABELS[format] ? format : "mp4";
  return { format: kind, quality: clipChoiceValue(kind, quality).split(":")[1] };
}

function clipChoiceLabel(format, quality) {
  const kind = CLIPPER_FORMAT_LABELS[format] || CLIPPER_FORMAT_LABELS.mp4;
  const qualityText = quality === "best" ? "best quality" : qualityLabel(format, quality);
  return `${kind}, ${qualityText}`;
}

function clipSaveChoices() {
  const choices = [];
  for (const format of Object.keys(CLIPPER_FORMAT_LABELS)) {
    for (const [quality] of CLIPPER_QUALITY[format] || []) {
      choices.push([clipChoiceValue(format, quality), clipChoiceLabel(format, quality)]);
    }
  }
  return choices;
}

function fillFormatSelect(select, format, quality) {
  select.replaceChildren();
  for (const [value, label] of clipSaveChoices()) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }
  select.value = clipChoiceValue(format, quality);
}

function clipFolderPath(value, fallback) {
  return clipSaveFolder(value) || clipSaveFolder(fallback);
}

function clipDisplayFolder(value) {
  return clipSaveFolder(value) || CLIPPER_DEFAULT_FOLDER;
}

const CLIPPER_MODIFIER_KEYS = new Set(["control", "alt", "shift", "meta", "os"]);

const CLIPPER_KEY_LABELS = {
  space: "Space",
  arrowleft: "Left",
  arrowright: "Right",
  arrowup: "Up",
  arrowdown: "Down",
  enter: "Enter",
  backspace: "Backspace",
  delete: "Delete",
  home: "Home",
  end: "End",
  pageup: "PageUp",
  pagedown: "PageDown",
  insert: "Insert",
};

function clipNormalizeKeyName(key) {
  const raw = String(key || "");
  if (raw === " " || raw === "Spacebar") return "space";
  if (raw.length === 1) return raw.toLowerCase();
  return raw.toLowerCase();
}

function clipParseChord(value) {
  const text = String(value || "").trim().toLowerCase();
  if (!text) return null;
  const parts = text.split("+").map((part) => part.trim()).filter(Boolean);
  if (!parts.length) return null;
  const key = clipNormalizeKeyName(parts.pop());
  const mods = { ctrl: false, alt: false, shift: false };
  for (const part of parts) {
    if (part === "ctrl" || part === "control") mods.ctrl = true;
    else if (part === "alt") mods.alt = true;
    else if (part === "shift") mods.shift = true;
    else return null;
  }
  if (!key || CLIPPER_MODIFIER_KEYS.has(key) || key === "escape" || key === "tab") return null;
  return { ...mods, key };
}

function clipChordId(chord) {
  if (!chord) return "";
  const parts = [];
  if (chord.ctrl) parts.push("ctrl");
  if (chord.alt) parts.push("alt");
  if (chord.shift) parts.push("shift");
  parts.push(chord.key);
  return parts.join("+");
}

function clipChordFromEvent(event) {
  if (!event || event.metaKey) return "";
  if (event.key === "Escape") return "escape";
  const key = clipNormalizeKeyName(event.key);
  if (!key || CLIPPER_MODIFIER_KEYS.has(key)) return "";
  return clipChordId({
    ctrl: !!event.ctrlKey,
    alt: !!event.altKey,
    shift: !!event.shiftKey,
    key,
  });
}

function clipHeldChordLabel(event) {
  const parts = [];
  if (event?.ctrlKey) parts.push("Ctrl");
  if (event?.altKey) parts.push("Alt");
  if (event?.shiftKey) parts.push("Shift");
  parts.push("…");
  return parts.join("+");
}

function clipEventMatchesChord(event, chordId) {
  const wanted = clipChordId(clipParseChord(chordId));
  return !!wanted && clipChordFromEvent(event) === wanted;
}

function clipStoredChord(value, fallback) {
  if (value === "") return "";
  return clipChordId(clipParseChord(value)) || fallback;
}

function clipMarkKeys(stored) {
  const inKey = clipStoredChord(stored?.markInKey, "i");
  let outKey = clipStoredChord(stored?.markOutKey, "o");
  if (inKey && outKey && inKey === outKey) outKey = "";
  return { inKey, outKey };
}

function clipKeyLabel(key) {
  const chord = clipParseChord(key);
  if (!chord) return "None";
  const parts = [];
  if (chord.ctrl) parts.push("Ctrl");
  if (chord.alt) parts.push("Alt");
  if (chord.shift) parts.push("Shift");
  parts.push(CLIPPER_KEY_LABELS[chord.key] || (chord.key.length === 1 ? chord.key.toUpperCase() : chord.key));
  return parts.join("+");
}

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
  const fallback = defaultQuality(format);
  select.replaceChildren();
  for (const [value, label] of options) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    select.append(option);
  }
  select.value = options.some(([value]) => value === preferred) ? preferred : fallback;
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

function clipperBrowserName(userAgent) {
  const ua = String(userAgent ?? globalThis.navigator?.userAgent ?? "");
  if (/Edg\//i.test(ua)) return "Edge";
  if (/OPR\//i.test(ua)) return "Opera";
  if (/Firefox\//i.test(ua) || /FxiOS\//i.test(ua)) return "Firefox";
  if (globalThis.navigator?.brave) return "Brave";
  if (/Chrome\//i.test(ua) || /Chromium\//i.test(ua) || /CriOS\//i.test(ua)) return "Chrome";
  if (globalThis.browser?.runtime?.getBrowserInfo) return "Firefox";
  return "";
}

function clipperExtensionsPage(userAgent) {
  const name = clipperBrowserName(userAgent);
  if (name === "Firefox") return "about:debugging";
  if (name === "Edge") return "edge://extensions";
  if (name === "Opera") return "opera://extensions";
  if (name === "Brave") return "brave://extensions";
  if (name === "Chrome") return "chrome://extensions";
  return "";
}

function clipperReloadHint(userAgent) {
  const name = clipperBrowserName(userAgent);
  const page = clipperExtensionsPage(userAgent);
  if (name === "Firefox") {
    return `Reload Clipper in Firefox at ${page}, allow it to talk to other programs, then try again.`;
  }
  if (name && page) {
    return `Reload Clipper in ${name} at ${page}, then try again.`;
  }
  return "Reload the Clipper add-on, then try again.";
}
