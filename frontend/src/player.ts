import { useRef, useState, useEffect } from "react";
import { persist, type Engine, type Article } from "./model";

type Mode = "one" | "all" | "word";
type State = "idle" | "loading" | "playing" | "paused";

export function usePlayer(book: Article, engine: Engine, finish: () => void) {
  const [line, setLine] = persist("line." + book.id, 0);
  const [speed, setSpeed] = persist("speed", 1);
  const [state, setState] = useState<State>("idle");
  const [mode, setMode] = useState<Mode>("one");
  const [info, setInfo] = useState({ engine: "", cached: false, reason: "" });
  const [error, setError] = useState("");
  const generation = useRef(0),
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
    audio.pause();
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
    if (scroll) {
      const el = document.getElementById("line-" + index);
      const rect = el?.getBoundingClientRect();
      if (
        el &&
        rect &&
        (rect.top < 92 || rect.bottom > window.innerHeight - 120)
      )
        el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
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
        setError("朗讀失敗，請檢查語音設定或本機服務。");
      }
    }
    async function load(position: number) {
      const unit = kind === "word" ? "word" : "sentence";
      try {
        const response = await fetch(
          "/api/audio/" +
            book.id +
            "/" +
            unit +
            "/" +
            position +
            "?engine=" +
            engine,
          { method: "POST", signal: abort.signal },
        );
        if (!response.ok) return null;
        return { blob: await response.blob(), headers: response.headers };
      } catch {
        return null;
      }
    }
    async function start(position: number, pending: ReturnType<typeof load>) {
      if (id !== generation.current) return;
      if (kind !== "word") select(position);
      setState("loading");
      const clip = await pending;
      if (id !== generation.current) return;
      if (!clip) return fail();
      setInfo({
        engine: clip.headers.get("x-engine") || "",
        cached: clip.headers.get("x-cached") === "1",
        reason: clip.headers.get("x-fallback") || "",
      });
      if (url.current) URL.revokeObjectURL(url.current);
      url.current = URL.createObjectURL(clip.blob);
      audio.src = url.current;
      audio.playbackRate = rate.current;
      audio.onerror = fail;
      try {
        await audio.play();
        if (id !== generation.current) return;
        setState("playing");
        const next =
          kind === "all" && position + 1 < book.count
            ? load(position + 1)
            : null;
        audio.onended = () => {
          if (id !== generation.current) return;
          if (next) void start(position + 1, next);
          else {
            stop();
            if (kind === "all") finish();
          }
        };
      } catch {
        fail();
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
