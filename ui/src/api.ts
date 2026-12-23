import type { WindowState } from "./types";

async function readJson(response: Response): Promise<WindowState> {
  return (await response.json()) as WindowState;
}

export async function fetchState(): Promise<WindowState> {
  const response = await fetch("/window");
  if (!response.ok) {
    throw new Error("Clipper is not running.");
  }
  return readJson(response);
}

export async function renameClip(itemId: string, name: string): Promise<void> {
  if (window.pywebview?.api) {
    await window.pywebview.api.rename(itemId, name);
    return;
  }
  await fetch("/window/rename", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: itemId, name }),
  });
}

export async function pickFolder(itemId: string, start: string): Promise<void> {
  if (window.pywebview?.api) {
    await window.pywebview.api.pick_folder(itemId, start);
    return;
  }
  await fetch("/window/pick", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: itemId, start }),
  });
}

export async function chooseBrowser(browser: string): Promise<void> {
  if (window.pywebview?.api?.choose_browser) {
    await window.pywebview.api.choose_browser(browser);
    return;
  }
  await fetch("/window/browser", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ browser }),
  });
}

export async function updateYtDlp(): Promise<void> {
  if (window.pywebview?.api?.update_ytdlp) {
    await window.pywebview.api.update_ytdlp();
    return;
  }
  await fetch("/window/ytdlp-update", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
}

export async function openPath(path: string): Promise<void> {
  if (!path) return;
  if (window.pywebview?.api) {
    await window.pywebview.api.open_path(path);
    return;
  }
  await fetch("/window/open", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path }),
  });
}

export function marksText(start?: string, end?: string): string {
  if (start && end) return `${start} – ${end}`;
  return start || end || "";
}

export function placeText(row: { path?: string; folder?: string } | null): string {
  return row?.path || row?.folder || "";
}
