/// <reference types="vite/client" />

interface ClipperApi {
  pick_folder: (itemId: string, start: string) => Promise<string>;
  open_path: (path: string) => Promise<void>;
  rename: (itemId: string, name: string) => Promise<boolean>;
  update_ytdlp?: () => Promise<unknown>;
  choose_browser?: (browser: string) => Promise<unknown>;
}

interface Window {
  pywebview?: { api: ClipperApi };
}
