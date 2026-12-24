/// <reference types="vite/client" />
import { useEffect, useRef, useState } from "react";
import type { Article } from "./model";

export type Download = { book: Article; bytes: number; starts?: number[] };
export type Downloads = Record<string, Download>;
type Clip = { data: ArrayBuffer; type: string; engine: string };

const supported = import.meta.env.PROD && window.isSecureContext &&
  "serviceWorker" in navigator && "indexedDB" in window;

let dbPromise: Promise<IDBDatabase> | undefined;
function open() {
  return dbPromise ??= new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open("hiyori-offline", 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore("books");
      req.result.createObjectStore("audio");
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function read<T>(request: IDBRequest<T>) {
  return new Promise<T>((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function listDownloads(): Promise<Downloads> {
  if (!supported) return {};
  const db = await open();
  const rows: Download[] = await read(db.transaction("books").objectStore("books").getAll());
  return Object.fromEntries(rows.map(row => [row.book.id, row]));
}

function commit(tx: IDBTransaction) {
  return new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onabort = () => reject(tx.error);
  });
}

// Publish the article, index and audio together. An interrupted download leaves
// the previous copy intact and never advertises a partially playable story.
async function replace(id: string, entry?: Download, clips = new Map<string, Clip>()) {
  const db = await open();
  const tx = db.transaction(["books", "audio"], "readwrite");
  const audio = tx.objectStore("audio");
  audio.delete(IDBKeyRange.bound([id], [id, []]));
  for (const [key, clip] of clips) audio.put(clip, [id, key]);
  if (entry) tx.objectStore("books").put(entry, id);
  else tx.objectStore("books").delete(id);
  await commit(tx);
}

export async function deviceClip(id: string, key: string) {
  const db = await open();
  const clip: Clip | undefined = await read(db.transaction("audio").objectStore("audio").get([id, key]));
  if (!clip) return;
  return new Response(clip.data, { headers: {
    "Content-Type": clip.type, "X-Engine": clip.engine, "X-Cached": "1", "X-Device": "1",
  } });
}

export async function rememberClip(id: string, key: string, blob: Blob, engine: string) {
  const data = await blob.arrayBuffer();
  const db = await open();
  const tx = db.transaction(["books", "audio"], "readwrite");
  const request = tx.objectStore("books").getKey(id);
  request.onsuccess = () => {
    if (request.result) tx.objectStore("audio").put({ data, type: blob.type, engine }, [id, key]);
  };
  await commit(tx);
}

async function save(book: Article, starts: number[] | undefined, signal: AbortSignal, progress: (n: string) => void) {
  const clips = new Map<string, Clip>();
  let bytes = 0;
  if (starts) {
    if (starts.length !== book.lines.length || starts.length !== book.count) throw Error();
    const keys = ["story/0", ...book.lines.map((_, i) => "sentence/" + i)];
    for (const key of keys) {
      progress(`儲存錄音 ${clips.size + 1} / ${keys.length}`);
      const r = await fetch(`/api/audio/${book.id}/${key}?engine=gemini`, {
        method: "POST", signal,
      });
      const type = r.headers.get("Content-Type") || "";
      if (!r.ok || r.headers.get("X-Engine") !== "gemini" ||
          r.headers.get("X-Cached") !== "1" || !type.startsWith("audio/")) throw Error();
      const data = await r.arrayBuffer();
      if (!data.byteLength) throw Error();
      bytes += data.byteLength;
      clips.set("gemini/" + key, { data, type, engine: "gemini" });
    }
  }
  signal.throwIfAborted();
  await replace(book.id, { book, bytes, starts }, clips);
}

export function useDownloads() {
  const [items, setItems] = useState<Downloads>({});
  const [ready, setReady] = useState(false);
  const [loaded, setLoaded] = useState(!supported);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const task = useRef<AbortController | null>(null);
  useEffect(() => {
    if (!supported) return;
    listDownloads().then(setItems).catch(() => setError("無法讀取裝置儲存空間。"))
      .finally(() => setLoaded(true));
    async function install() {
      const sw = navigator.serviceWorker;
      const current = await sw.getRegistration();
      if (!current?.active) {
        const registration = await sw.register("/sw.js", { updateViaCache: "none" });
        const worker = registration.installing;
        worker?.addEventListener("statechange", () => {
          if (worker.state === "redundant" && !registration.active)
            setError("離線功能安裝失敗，請確認連線及裝置空間後重新整理。");
        });
      }
      await sw.ready;
      setReady(true);
    }
    void install().catch(() => setError("離線功能啟動失敗，請重新整理。"));
  }, []);

  async function change(book: Article, starts?: number[], remove = false) {
    if (task.current) return;
    const abort = new AbortController();
    task.current = abort;
    setError("");
    setProgress(remove ? "正在移除" : "正在儲存");
    try {
      if (remove) await replace(book.id);
      else {
        void navigator.storage?.persist?.().catch(() => {});
        await save(book, starts, abort.signal, setProgress);
      }
      setItems(await listDownloads());
    } catch (e) {
      if (!abort.signal.aborted) setError(e instanceof DOMException && e.name === "QuotaExceededError"
        ? "裝置空間不足，請先移除其他下載。"
        : "無法更新離線資料，請確認連線及裝置空間。");
    } finally {
      setProgress("");
      task.current = null;
    }
  }
  return { supported, items, loaded, ready, progress, error, change, cancel: () => task.current?.abort() };
}
