export type ClipRow = {
  id?: string;
  name?: string;
  title?: string;
  start?: string;
  end?: string;
  folder?: string;
  path?: string;
  busy?: boolean;
  done?: boolean;
  failed?: boolean;
};

export type YtDlpState = {
  current: string;
  latest: string;
  available: boolean;
  checking: boolean;
  updating: boolean;
  message: string;
};

export type ToolState = {
  yt_dlp: boolean;
  ffmpeg: boolean;
  ffprobe: boolean;
  js_runtime: boolean;
};

export type WindowState = {
  ok: boolean;
  status: string;
  clip: ClipRow | null;
  queue: ClipRow[];
  history: ClipRow[];
  progress: number;
  activity: string;
  log: string[];
  ytdlp?: YtDlpState;
  tools?: ToolState;
  tools_error?: string;
};
