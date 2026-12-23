import { useEffect, useMemo, useRef, useState } from "react";
import { Check, FolderOpen, LoaderCircle, Pencil, Settings } from "lucide-react";
import { chooseBrowser, fetchState, marksText, pickFolder, placeText, renameClip, updateYtDlp } from "./api";
import type { BrowserChoice, ClipRow, WindowState } from "./types";

const emptyState: WindowState = {
  ok: false,
  status: "Ready",
  clip: null,
  queue: [],
  history: [],
  progress: 0,
  activity: "",
  log: [],
  ytdlp: {
    current: "",
    latest: "",
    available: false,
    checking: false,
    updating: false,
    message: "",
  },
};

function BrowserIcon({ id }: { id: string }) {
  if (id === "firefox") {
    return (
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
        <circle cx="16" cy="16" r="15" fill="#20123a" />
        <path fill="#ff7139" d="M25.8 10.2c-1.2-2.8-3.6-4.8-6.5-5.6 1.8 1.7 2.8 3.7 3 5.8-2.2-2.7-5.3-4.2-8.8-4.2-1.3 0-2.6.2-3.8.7 2.3.4 4.2 1.6 5.5 3.4-3.8-.4-7.2 1.3-9.2 4.3 1.5-.8 3.2-1.1 4.9-.8-3.3 2-5.1 5.4-5.1 9.1 0 .6 0 1.2.1 1.8 1.3-3.6 4.3-6.2 8-7.1-1.6 1.8-2.4 4-2.4 6.4 0 4.6 3.3 8.4 7.7 9.2-2.5-1.8-4-4.6-4-7.7 0-3.6 2-6.7 5.1-8.3 1.2 2.3 1.7 4.8 1.4 7.3 2.3-2.2 3.6-5.2 3.6-8.5 0-2-.5-3.9-1.5-5.8z" />
        <circle cx="18.5" cy="18.2" r="4.1" fill="#ffbd4f" />
      </svg>
    );
  }
  if (id === "chrome") {
    return (
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
        <circle cx="16" cy="16" r="15" fill="#f4f4f4" />
        <path fill="#ea4335" d="M16 3a13 13 0 0 1 11.3 6.6H16a6.4 6.4 0 0 0-5.5 3.2L5.2 8.2A13 13 0 0 1 16 3z" />
        <path fill="#fbbc05" d="M27.3 9.6A13 13 0 0 1 16 29l5.5-9.6A6.4 6.4 0 0 0 22.4 16h4.9z" />
        <path fill="#34a853" d="M16 29A13 13 0 0 1 4.7 9.6L10.5 19A6.4 6.4 0 0 0 16 22.4 6.4 6.4 0 0 0 21.5 19.4L16 29z" />
        <circle cx="16" cy="16" r="5.2" fill="#4285f4" />
        <circle cx="16" cy="16" r="3.1" fill="#fff" />
      </svg>
    );
  }
  if (id === "edge") {
    return (
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
        <circle cx="16" cy="16" r="15" fill="#0c59a4" />
        <path fill="#37c2b0" d="M7.2 20.8c1.8 4 5.6 6.4 10.2 6.4 4.8 0 8.6-2.6 10.2-6.5-2.3 2.2-5.3 3.3-8.6 3.3-5.2 0-8.8-2.8-8.8-6.8 0-3.3 2.5-5.8 6.4-6.6-4.8.4-8.8 3.4-9.4 10.2z" />
        <path fill="#fff" d="M25.8 12.4c-1.3-4.2-5-7-9.6-7-1.8 0-3.5.5-5 1.3 4.7.3 8.2 3.2 8.2 7.2 0 1.4-.4 2.6-1.2 3.6 3.3-.4 6.1-2.2 7.6-5.1z" />
      </svg>
    );
  }
  if (id === "brave") {
    return (
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
        <circle cx="16" cy="16" r="15" fill="#fb542b" />
        <path fill="#fff" d="M16 6.2 24.8 11v6.4c0 4.6-3.3 8.2-8.8 9.6-5.5-1.4-8.8-5-8.8-9.6V11L16 6.2zm0 3.1-5.6 3v4.7c0 3 2.1 5.5 5.6 6.6 3.5-1.1 5.6-3.6 5.6-6.6v-4.7L16 9.3z" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden="true">
      <circle cx="16" cy="16" r="15" fill="#1d4f91" />
      <circle cx="16" cy="16" r="8" fill="none" stroke="#9fd0ff" strokeWidth="2" />
      <path fill="#9fd0ff" d="M16 8.5 18.2 16 16 23.5 13.8 16z" />
    </svg>
  );
}

function statusTone(status: string): string {
  if (status === "Saved") return "text-ok";
  if (status === "Not saved") return "text-danger";
  if (status === "Saving…") return "text-accent";
  return "text-muted";
}

function Row({
  row,
  editing,
  draft,
  onDraft,
  onBeginRename,
  onCommit,
  onCancel,
  onPickFolder,
}: {
  row: ClipRow;
  editing: boolean;
  draft: string;
  onDraft: (value: string) => void;
  onBeginRename: (row: ClipRow) => void;
  onCommit: () => void;
  onCancel: () => void;
  onPickFolder: (row: ClipRow) => void;
}) {
  const place = placeText(row);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) inputRef.current?.select();
  }, [editing]);

  return (
    <div className="w-full rounded-md px-2.5 py-2 text-left transition-colors hover:bg-hover-soft">
      <div className="flex items-baseline justify-between gap-3">
        {editing ? (
          <input
            ref={inputRef}
            value={draft}
            onChange={(event) => onDraft(event.target.value)}
            onBlur={() => onCommit()}
            onKeyDown={(event) => {
              if (event.key === "Enter") onCommit();
              if (event.key === "Escape") onCancel();
            }}
            className="min-w-0 flex-1 rounded-md border border-accent bg-raised px-2 py-1 text-[13px] text-ink outline-none"
          />
        ) : (
          <button
            type="button"
            onClick={() => onBeginRename(row)}
            className="min-w-0 truncate text-left text-[13px] font-medium text-ink hover:underline"
          >
            {row.name || "Clip"}
          </button>
        )}
        <span className="shrink-0 text-[11px] text-accent">{marksText(row.start, row.end)}</span>
      </div>
      <p className="mt-0.5 truncate text-[12px] text-muted">{row.title || "Untitled video"}</p>
      <button
        type="button"
        onClick={() => onPickFolder(row)}
        className="mt-1 max-w-full truncate text-left text-[11px] text-faint hover:text-muted hover:underline"
      >
        {place || "Project clips folder"}
      </button>
    </div>
  );
}

export default function App() {
  const [state, setState] = useState<WindowState>(emptyState);
  const [online, setOnline] = useState(true);
  const [editingId, setEditingId] = useState("");
  const [draft, setDraft] = useState("");
  const [shownProgress, setShownProgress] = useState(0);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [browserBusy, setBrowserBusy] = useState("");
  const [browserNote, setBrowserNote] = useState("");
  const nameRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const picking = useRef(false);
  const skipCommit = useRef(false);
  const clip = state.clip;
  const place = placeText(clip);
  const editing = Boolean(clip?.id && editingId === clip.id);
  const ytdlp = state.ytdlp;
  const ytdlpBusy = Boolean(ytdlp?.updating || state.status === "Saving…");
  const ytdlpNote = ytdlp?.updating
    ? "Updating yt-dlp…"
    : ytdlp?.available
      ? `yt-dlp ${ytdlp.latest} is available`
      : ytdlp?.current
        ? `yt-dlp ${ytdlp.current}`
        : ytdlp?.checking
          ? "Checking yt-dlp…"
          : "yt-dlp";

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const next = await fetchState();
        if (!alive) return;
        setState(next);
        setOnline(true);
      } catch {
        if (!alive) return;
        setOnline(false);
      }
    };
    tick();
    const id = window.setInterval(tick, 400);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);

  useEffect(() => {
    const target = state.progress;
    const id = window.setInterval(() => {
      setShownProgress((current) => {
        const delta = target - current;
        if (Math.abs(delta) < 0.2) return target;
        return current + delta * 0.18;
      });
    }, 16);
    return () => window.clearInterval(id);
  }, [state.progress]);

  useEffect(() => {
    if (editing) nameRef.current?.select();
  }, [editing]);

  useEffect(() => {
    const node = logRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [state.log]);

  const queueLabel = useMemo(() => {
    if (!state.queue.length) return "Idle";
    return `${state.queue.length} waiting`;
  }, [state.queue.length]);

  function beginRename(row: ClipRow | null) {
    if (!row?.id) return;
    skipCommit.current = false;
    setDraft(row.name || "");
    setEditingId(row.id);
  }

  function cancelRename() {
    skipCommit.current = true;
    setEditingId("");
  }

  async function commitName() {
    if (skipCommit.current) {
      skipCommit.current = false;
      return;
    }
    const itemId = editingId;
    const currentName =
      (clip?.id === itemId ? clip.name : "") ||
      state.queue.find((row) => row.id === itemId)?.name ||
      state.history.find((row) => row.id === itemId)?.name ||
      "";
    const value = draft.trim();
    setEditingId("");
    if (!itemId || !value || value === currentName) return;
    await renameClip(itemId, value);
  }

  async function chooseFolder(row: ClipRow | null) {
    if (!row?.id || picking.current) return;
    picking.current = true;
    try {
      await pickFolder(row.id, placeText(row));
    } finally {
      picking.current = false;
    }
  }

  async function pickBrowser(browser: BrowserChoice) {
    if (!browser.supported || browserBusy) return;
    setBrowserBusy(browser.id);
    setBrowserNote("");
    try {
      await chooseBrowser(browser.id);
      const next = await fetchState();
      setState(next);
      setBrowserNote(next.browser?.hint || `${browser.name} is ready.`);
    } catch {
      setBrowserNote("Clipper could not switch to that browser.");
    } finally {
      setBrowserBusy("");
    }
  }

  return (
    <div className="flex h-full bg-rail text-ink">
      <main className="flex min-w-0 flex-1 flex-col bg-panel">
        <header className="flex items-center justify-between border-b border-line px-6 py-4">
          <div className="flex items-center gap-3">
            <img src="./clipper-icon.png" alt="" className="h-9 w-9" />
            <div>
              <p className="text-[11px] font-medium tracking-[0.16em] text-faint uppercase">Clipper</p>
              <h1 className="mt-1 text-[22px] font-semibold tracking-tight">
                {clip?.title || "Waiting for a save"}
              </h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className={`flex items-center gap-2 text-[13px] ${statusTone(state.status)}`}>
              {state.status === "Saving…" ? <LoaderCircle size={15} className="animate-spin" /> : null}
              {state.status === "Saved" ? <Check size={15} /> : null}
              <span>{online ? state.status : "Window offline"}</span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-faint">
              <span
                className={`h-2 w-2 rounded-full ${
                  !online ? "bg-danger" : state.status === "Saving…" ? "bg-accent" : "bg-ok"
                }`}
              />
              <span>{online ? "On" : "Off"}</span>
            </div>
            <button
              type="button"
              onClick={() => setSettingsOpen((open) => !open)}
              className="rounded-md bg-raised p-2 text-muted hover:bg-hover-soft hover:text-ink"
              title="Settings"
              aria-label="Settings"
            >
              <Settings size={16} />
            </button>
          </div>
        </header>
        {state.tools_error ? (
          <p className="border-b border-line bg-raised px-6 py-2 text-[12px] text-danger">{state.tools_error}</p>
        ) : null}
        {settingsOpen ? (
          <section className="border-b border-line bg-sidebar px-6 py-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[12px] font-medium tracking-[0.14em] text-faint uppercase">Choose browser</h2>
              <p className="text-[12px] text-muted">
                Default: {state.browser?.default?.name || "unknown"}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {(state.browser?.browsers || []).map((browser) => {
                const selected = state.browser?.chosen === browser.id;
                const disabled = !browser.supported || !browser.installed || Boolean(browserBusy);
                return (
                  <button
                    key={browser.id}
                    type="button"
                    disabled={disabled}
                    onClick={() => void pickBrowser(browser)}
                    className={`flex items-center gap-3 rounded-xl border px-3 py-3 text-left ${
                      selected ? "border-accent bg-raised" : "border-line bg-panel hover:bg-hover-soft"
                    } disabled:opacity-45`}
                  >
                    <BrowserIcon id={browser.id} />
                    <span>
                      <span className="block text-[13px] font-medium text-ink">{browser.name}</span>
                      <span className="block text-[11px] text-faint">
                        {!browser.supported
                          ? "Not supported"
                          : browser.installed
                            ? selected
                              ? "Selected"
                              : "Installed"
                            : "Not found"}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
            <p className="mt-3 text-[12px] text-muted">{browserNote || state.browser?.hint}</p>
          </section>
        ) : null}
        <div className="flex items-center justify-between gap-3 border-b border-line px-6 py-2">
          <p className={`text-[12px] ${ytdlp?.available ? "text-accent" : "text-muted"}`}>
            {ytdlp?.message || ytdlpNote}
          </p>
          <button
            type="button"
            disabled={!online || ytdlpBusy}
            onClick={() => void updateYtDlp()}
            className="rounded-md bg-raised px-2.5 py-1 text-[12px] text-ink hover:bg-hover-soft disabled:opacity-60"
          >
            {ytdlp?.updating ? "Updating…" : "Update yt-dlp"}
          </button>
        </div>

        <section className="grid min-h-0 flex-1 grid-cols-[minmax(0,1.15fr)_minmax(280px,0.85fr)]">
          <div className="flex min-h-0 flex-col border-r border-line">
            <div className="px-6 py-5">
              <div className="rounded-xl border border-line bg-sidebar p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] tracking-[0.14em] text-faint uppercase">File name</p>
                    {editing ? (
                      <input
                        ref={nameRef}
                        value={draft}
                        onChange={(event) => setDraft(event.target.value)}
                        onBlur={() => void commitName()}
                        onKeyDown={(event) => {
                          if (event.key === "Enter") void commitName();
                          if (event.key === "Escape") cancelRename();
                        }}
                        className="mt-2 w-full rounded-md border border-accent bg-raised px-2.5 py-1.5 text-[15px] text-ink outline-none"
                      />
                    ) : (
                      <button
                        type="button"
                        disabled={!clip}
                        onClick={() => beginRename(clip)}
                        className="mt-2 flex max-w-full items-center gap-2 text-left text-[16px] font-medium disabled:text-muted"
                      >
                        <span className="truncate hover:underline">{clip?.name || "No clip yet"}</span>
                        {clip ? <Pencil size={13} className="shrink-0 text-faint" /> : null}
                      </button>
                    )}
                  </div>
                  <div className="rounded-md bg-raised px-2.5 py-1 text-[12px] text-accent">
                    {marksText(clip?.start, clip?.end) || "No marks"}
                  </div>
                </div>

                <button
                  type="button"
                  disabled={!clip}
                  onClick={() => void chooseFolder(clip)}
                  className="mt-4 flex w-full items-center gap-2 rounded-md bg-raised px-3 py-2 text-left text-[13px] text-muted hover:bg-hover-soft disabled:opacity-60"
                >
                  <FolderOpen size={15} className="shrink-0 text-accent" />
                  <span className="inline-block max-w-full truncate hover:underline">{place || "Choose a folder"}</span>
                </button>

                <div className="mt-4">
                  <div className="mb-2 flex items-center justify-between text-[12px] text-muted">
                    <span>{state.activity || "Ready for the next save"}</span>
                    <span>{Math.round(shownProgress)}%</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-raised">
                    <div
                      className="h-full rounded-full bg-accent transition-[width] duration-150"
                      style={{ width: `${Math.max(0, Math.min(shownProgress, 100))}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-auto flex flex-col px-6 pb-5">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-[12px] font-medium tracking-[0.14em] text-faint uppercase">Log</h2>
                <span className="text-[11px] text-faint">{state.log.length} lines</span>
              </div>
              <div
                ref={logRef}
                className="h-36 overflow-auto rounded-xl border border-line bg-log px-3 py-3 font-mono text-[12px] leading-5 text-log-ink select-text"
              >
                {state.log.length ? (
                  state.log.map((line, index) => (
                    <div key={`${index}-${line}`} className="whitespace-pre-wrap">
                      {line}
                    </div>
                  ))
                ) : (
                  <p className="text-faint">Download notes will show up here.</p>
                )}
              </div>
            </div>
          </div>

          <aside className="flex min-h-0 flex-col bg-sidebar">
            <section className="flex min-h-0 flex-1 flex-col border-b border-line">
              <div className="flex items-center justify-between px-4 py-3">
                <h2 className="text-[12px] font-medium tracking-[0.14em] text-faint uppercase">Queue</h2>
                <span className="text-[11px] text-faint">{queueLabel}</span>
              </div>
              <div className="min-h-0 flex-1 space-y-0.5 overflow-auto px-2 pb-3">
                {state.queue.length ? (
                  state.queue.map((row) => (
                    <Row
                      key={row.id || row.name}
                      row={row}
                      editing={editingId === row.id}
                      draft={draft}
                      onDraft={setDraft}
                      onBeginRename={beginRename}
                      onCommit={() => void commitName()}
                      onCancel={cancelRename}
                      onPickFolder={(item) => void chooseFolder(item)}
                    />
                  ))
                ) : (
                  <p className="px-2.5 py-3 text-[13px] text-faint">Nothing in the queue.</p>
                )}
              </div>
            </section>

            <section className="flex min-h-0 flex-1 flex-col">
              <div className="flex items-center justify-between px-4 py-3">
                <h2 className="text-[12px] font-medium tracking-[0.14em] text-faint uppercase">History</h2>
                <span className="text-[11px] text-faint">{state.history.length}</span>
              </div>
              <div className="min-h-0 flex-1 space-y-0.5 overflow-auto px-2 pb-3">
                {state.history.length ? (
                  state.history.map((row) => (
                    <Row
                      key={row.id || row.path || row.name}
                      row={row}
                      editing={editingId === row.id}
                      draft={draft}
                      onDraft={setDraft}
                      onBeginRename={beginRename}
                      onCommit={() => void commitName()}
                      onCancel={cancelRename}
                      onPickFolder={(item) => void chooseFolder(item)}
                    />
                  ))
                ) : (
                  <p className="px-2.5 py-3 text-[13px] text-faint">Saved clips will land here.</p>
                )}
              </div>
            </section>
          </aside>
        </section>
      </main>
    </div>
  );
}
