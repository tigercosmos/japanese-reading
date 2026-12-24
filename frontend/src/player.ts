import { useRef, useState, useEffect } from "react";
import { persist, type Engine, type Article } from "./model";
import { deviceClip, rememberClip } from "./offline";

type Mode = "one" | "loop" | "all" | "word";
type State = "idle" | "loading" | "playing" | "paused";

export function usePlayer(book: Article, engine: Engine, finish: () => void, starts?: number[], downloaded = false, offline = false) {
  const [line, setLine] = persist("line." + book.id, 0);
  const [speed, setSpeed] = persist("speed", 1);
  const [state, setState] = useState<State>("idle");
  const [mode, setMode] = useState<Mode>("one");
  const [info, setInfo] = useState({ engine: "", cached: false, reason: "" });
  const [error, setError] = useState("");
  const generation = useRef(0),
    undecodable = useRef(new Set<string>()),
    [audio] = useState(() => new Audio()),
    rate = useRef(speed);
  const url = useRef(""),
    controller = useRef<AbortController | null>(null);
  const current = Math.min(line, book.count - 1);
  function clear() {
    generation.current++;
    controller.current?.abort();
    audio.onended = null;
    audio.onerror = null;
    audio.ontimeupdate = null;
    audio.pause();
    audio.loop = false;
    if (url.current) URL.revokeObjectURL(url.current);
    url.current = "";
  }
  function stop() {
    clear();
    setState("idle");
    setError("");
  }
  useEffect(() => {
    stop();
    setInfo({ engine: "", cached: false, reason: "" });
    return clear;
  }, [engine]);
  function changeRate(value: number) {
    setSpeed(value);
    rate.current = value;
    audio.playbackRate = value;
  }
  function select(index: number, scroll = true) {
    setLine(index);
    if (!scroll) return;
    const line = document.getElementById("line-" + index)?.getBoundingClientRect();
    if (!line) return;

    const tools = document.querySelector(".tools");
    // The toolbar may still be below the banner when playback starts.
    const top = tools
      ? parseFloat(getComputedStyle(tools).top) + tools.getBoundingClientRect().height
      : 0;
    const bottom = document.querySelector("footer")?.getBoundingClientRect().top
      ?? window.innerHeight;
    if (line.top >= top && line.bottom <= bottom) return;

    const padding = Math.max(0, (bottom - top - line.height) / 2);
    window.scrollBy({ top: line.top - top - padding, behavior: "smooth" });
  }
  function play(index: number, kind: Mode = "one") {
    stop();
    const id = generation.current;
    const abort = new AbortController();
    controller.current = abort;
    setMode(kind);
    function fail() {
      if (id === generation.current) {
        stop();
        setError(offline ? "這段語音尚未存在此裝置，請連線後再播放。" : "朗讀失敗，請檢查語音設定或本機服務。");
      }
    }
    const sourceEngine = engine === "gemini" && !starts ? "mac" : engine;
    const continuous = sourceEngine === "gemini" && kind === "all";
    const unit = continuous ? "story" : kind === "word" ? "word" : "sentence";
    async function load(position: number) {
      const key = unit + "/" + position;
      const retry = sourceEngine !== "mac" && undecodable.current.has(sourceEngine + key);
      const source = retry ? "mac" : sourceEngine;
      try {
        const localKey = (unit === "word" && source === "gemini" ? "mac" : source) + "/" + key;
        let response = downloaded ? await deviceClip(book.id, localKey).catch(() => undefined) : undefined;
        if (!response && downloaded && source === "auto" && (offline || !navigator.onLine))
          response = await deviceClip(book.id, "mac/" + key).catch(() => undefined);
        if (!response) {
          if (offline || !navigator.onLine) return null;
          response = await fetch(
            `/api/audio/${book.id}/${key}?engine=${source}`,
            { method: "POST", signal: abort.signal },
          );
        }
        if (!response.ok) return null;
        const blob = await response.blob();
        const actual = response.headers.get("x-engine");
        if (downloaded && actual && actual !== "gemini" && !response.headers.has("x-device")) {
          const prefix = actual === "chirp" ? "auto" : actual;
          void rememberClip(book.id, prefix + "/" + key, blob, actual).catch(() => {});
        }
        return { blob, headers: response.headers, key, retry };
      } catch {
        return null;
      }
    }
    type Clip = ReturnType<typeof load>;
    async function start(position: number, pending: Clip, next: Clip | null = null) {
      if (id !== generation.current) return;
      if (kind !== "word") select(position);
      setState("loading");
      const clip = await pending;
      if (id !== generation.current) return;
      if (!clip) return fail();
      setInfo({
        engine: clip.headers.get("x-engine") || "",
        cached: clip.headers.get("x-cached") === "1",
        reason: clip.retry ? "decode" : clip.headers.get("x-fallback") || "",
      });
      if (url.current) URL.revokeObjectURL(url.current);
      url.current = URL.createObjectURL(clip.blob);
      audio.src = url.current;
      audio.loop = kind === "loop";
      audio.playbackRate = rate.current;
      let failed = false;
      function playbackError() {
        if (failed || id !== generation.current) return;
        failed = true;
        audio.onerror = audio.onended = null;
        if (!continuous && sourceEngine !== "mac" && clip && clip.headers.get("x-engine") !== "mac" && !clip.retry) {
          undecodable.current.add(sourceEngine + clip.key);
          void start(position, load(position), next);
        } else fail();
      }
      audio.onerror = playbackError;
      try {
        await audio.play();
        if (failed || id !== generation.current) return;
        setState("playing");
        if (continuous && starts) {
          let index = 0;
          audio.ontimeupdate = () => {
            if (id !== generation.current) return;
            const previous = index;
            while (index + 1 < starts.length && audio.currentTime >= starts[index + 1]) index++;
            if (index !== previous) select(index);
          };
        } else if (kind === "all" && position + 1 < book.count)
          next ??= load(position + 1);
        audio.onended = () => {
          if (id !== generation.current) return;
          if (next) void start(position + 1, next);
          else {
            if (continuous) select(book.count - 1);
            stop();
            if (kind === "all") finish();
          }
        };
      } catch (error) {
        if (error instanceof DOMException && error.name === "NotSupportedError")
          playbackError();
        else if (!failed) fail();
      }
    }
    void start(index, load(index));
  }
  function main() {
    if (state === "loading") stop();
    else if (state === "playing") {
      audio.pause();
      setState("paused");
    } else if (state === "paused") {
      const id = generation.current;
      audio
        .play()
        .then(() => {
          if (id === generation.current) setState("playing");
        })
        .catch(() => {
          if (id === generation.current) stop();
        });
    } else void play(current);
  }
  return {
    state,
    mode,
    info,
    current,
    speed,
    error,
    play,
    stop,
    main,
    changeRate,
    select,
  };
}
