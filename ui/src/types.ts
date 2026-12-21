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

export type WindowState = {
  ok: boolean;
  status: string;
  clip: ClipRow | null;
  queue: ClipRow[];
  history: ClipRow[];
  progress: number;
  activity: string;
  log: string[];
};
