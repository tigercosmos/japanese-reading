import { sourceNote } from "./sourceNotes";
import { createRoot } from "react-dom/client";
import { useState, useEffect, useMemo, useRef, type ReactNode } from "react";
import {
  BookOpen,
  LibraryBig,
  Settings2,
  Bookmark,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  ExternalLink,
  BookOpenCheck,
  Headphones,
  NotebookPen,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Repeat1,
  Volume2,
  X,
  Search,
  AudioLines,
  LoaderCircle,
  ListMusic,
  CheckCircle2,
  CalendarDays,
  Languages,
  Download,
  WifiOff,
  Trash2,
} from "lucide-react";
import {
  get,
  persist,
  toggle,
  levels,
  type Article,
  type Summary,
  type Voice,
  type Engine,
} from "./model";
import { usePlayer } from "./player";
import { PrepareStory, useNarration } from "./narration";
import { useDownloads, type Downloads } from "./offline";
import "./style.css";

function IconButton({
  label,
  onClick,
  children,
  active,
  disabled = false,
  style = "",
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
  active?: boolean;
  disabled?: boolean;
  style?: string;
}) {
  return (
    <button
      title={label}
      aria-label={label}
      aria-pressed={active}
      onClick={onClick}
      disabled={disabled}
      className={"icon " + style + (active ? " on" : "")}
    >
      {children}
    </button>
  );
}
function Level({ level }: { level: string }) {
  return (
    <span className={"level n" + level[1]}>
      {level.slice(0, 2)}
      {level[2] && " " + level[2]}
    </span>
  );
}
function Paper({
  book,
  saved,
  save,
  done,
  complete,
  engine,
  narration,
  downloads,
  outdated,
  offline,
  pinPlayback,
  settings,
}: {
  book: Article;
  saved: boolean;
  save: () => void;
  done: boolean;
  complete: () => void;
  engine: Engine;
  narration: ReturnType<typeof useNarration>;
  downloads: ReturnType<typeof useDownloads>;
  outdated: boolean;
  offline: boolean;
  pinPlayback: (id: string) => void;
  settings: () => void;
}) {
  const copy = downloads.items[book.id];
  const audio = usePlayer(book, engine, complete, narration.starts, !!copy && !outdated, offline);
  const active = audio.state !== "idle";
  useEffect(() => {
    if (!active || !offline) return;
    pinPlayback(book.id);
    return () => pinPlayback("");
  }, [active, offline, book.id, pinPlayback]);
  const selected = engine === "gemini" && !narration.starts ? "mac" : engine;
  const [size, setSize] = persist("size", 22);
  const available = book.zh?.length === book.lines.length;
  const [showZh, setShowZh] = persist("showZh", false);
  const [marks, setMarks] = persist("marks", [true, true, true]);
  const [tab, setTab] = useState(0),
    [filter, setFilter] = useState(""),
    [drawer, setDrawer] = useState(false);
  const [focused, setFocused] = useState(-1);
  const notes = tab ? book.grammar : book.words;
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") setDrawer(false);
      if (
        e.repeat ||
        document.querySelector("dialog[open]") ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        e.target instanceof HTMLSelectElement ||
        e.target instanceof HTMLInputElement
      )
        return;
      if (e.code === "Space" && !(e.target instanceof HTMLButtonElement)) {
        e.preventDefault();
        audio.main();
      }
      if (e.key === "ArrowRight" && audio.current < book.count - 1)
        audio.play(audio.current + 1);
      if (e.key === "ArrowLeft" && audio.current > 0)
        audio.play(audio.current - 1);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function openNote(type: number, index: number) {
    setTab(type);
    setFilter("");
    setFocused(index);
    if (window.innerWidth <= 820) setDrawer(true);
    requestAnimationFrame(() => {
      const el = document.getElementById("note-" + index);
      if (el && list.current) list.current.scrollTop = el.offsetTop - 12;
    });
  }
  function jump(index: number) {
    const row = book.parts.findIndex((parts) =>
      parts.some((piece) => piece[tab + 2] === index),
    );
    if (row !== -1) {
      audio.stop();
      audio.select(row);
      setFocused(index);
      setDrawer(false);
    }
  }
  const reading = audio.state === "playing",
    busy = audio.state === "loading";
  const all = audio.mode === "all" && audio.state !== "idle";
  const looping = audio.mode === "loop" && audio.state !== "idle";
  const note = sourceNote(book.id);
  const cat = book.title === "まねきねこ";
  const local = selected === "mac" || (audio.info.engine === "mac" &&
    (audio.state !== "idle" || engine !== "gemini" || audio.info.reason === "decode"));
  const reason = (
    {
      permission: "Google 未授權",
      offline: "離線備援",
      quota: "Google 配額已滿",
      limit: "已達字元上限",
      length: "超過單次字數",
      rejected: "Google 拒絕此句",
      usage: "無法確認用量",
      config: "用量上限設定錯誤",
      decode: "雲端音檔無法播放",
      setup: "Gemini 尚未設定",
      budget: "Gemini 預算不足",
      unavailable: "找不到專案或模型",
    } as Record<string, string>
  )[audio.info.reason];
  return (
    <>
      <main className="layout wrap">
        <article className="paper">
          <section className={"banner" + (cat ? " cat" : "")}>
            <div className="meta">
              <Level level={book.level} />
              <span className="category">
                {book.source === "Dino Kids"
                  ? "日本昔話"
                  : book.source.split("（")[0]}
              </span>
            </div>
            <h1
              lang="ja"
              className={
                book.title.length > 15
                  ? "long"
                  : book.title.length > 8
                    ? "mid"
                    : ""
              }
            >
              {book.title}
            </h1>
            <div className="details">
              <Clock3 />
              {Math.ceil(book.chars / 225)} 分鐘
              <i />共 {book.count} 句<i />
              <a href={book.url} target="_blank" rel="noreferrer">
                {book.source === "Dino Kids" ? book.source : "原文出處"}{" "}
                <ExternalLink />
              </a>
            </div>
            <IconButton
              label={saved ? "取消收藏" : "收藏文章"}
              onClick={save}
              active={saved}
              style="save"
            >
              <Bookmark fill={saved ? "currentColor" : "none"} />
            </IconButton>
          </section>
          {downloads.supported && (
            <div className="device-bar">
              <span role="status">
                {downloads.error || downloads.progress || (outdated
                  ? "有新版文章" : copy?.starts
                  ? `文章與錄音已下載 · ${(copy.bytes / 1048576).toFixed(1)} MB`
                  : copy ? "文章已下載" : !downloads.ready ? "準備離線功能中…" :
                    narration.starts ? "可離線閱讀及聆聽" : "可離線閱讀")}
              </span>
              {downloads.progress ? (
                <button onClick={downloads.cancel}>取消</button>
              ) : (
                <>
                  {!offline && (!copy || outdated || (!copy.starts && narration.starts)) &&
                    <button disabled={!downloads.ready || narration.state === "loading"}
                      onClick={() => void downloads.change(book, narration.starts)}>
                      <Download />{outdated ? "更新" : "下載"}{narration.starts ? "文章與錄音" : "文章"}
                    </button>}
                  {copy && <button aria-label="移除離線下載" onClick={() => {
                    if (window.confirm("移除此裝置的文章和錄音？Mac 上的原檔會保留。"))
                      void downloads.change(book, undefined, true);
                  }}><Trash2 /></button>}
                </>
              )}
            </div>
          )}
          <div className="tools">
            {["振假名", "生詞", "文法"].map((label, i) => (
              <button
                key={label}
                role="switch"
                aria-checked={marks[i]}
                className={"switch s" + i}
                onClick={() =>
                  setMarks(marks.map((v, j) => (i === j ? !v : v)))
                }
              >
                <span />
                {label}
              </button>
            ))}
            <button
              className="translate"
              disabled={!available}
              aria-pressed={showZh && available}
              title={!available ? "這篇尚未提供中文翻譯" : showZh ? "隱藏中文翻譯" : "顯示中文翻譯"}
              onClick={() => setShowZh(!showZh)}
            >
              <Languages aria-hidden="true" />
              {available ? "翻譯" : "待翻譯"}
            </button>
            <div className="fontsize">
              <button
                onClick={() => setSize(Math.max(16, size - 2))}
                disabled={size <= 16}
                aria-label="縮小文字"
              >
                A<sup>−</sup>
              </button>
              <i />
              <button
                onClick={() => setSize(Math.min(32, size + 2))}
                disabled={size >= 32}
                aria-label="放大文字"
              >
                A<sup>+</sup>
              </button>
            </div>
          </div>
          {note && (
            <p className="source-note">
              {note}
              <a href={book.url} target="_blank" rel="noreferrer">查看原文</a>
            </p>
          )}
          <section className="text" lang="ja" style={{ fontSize: size }}>
            {book.parts.map((parts, i) => (
              <div
                className={"line" + (i === audio.current ? " active" : "")}
                key={i}
                id={"line-" + i}
                onClick={() => {
                  audio.stop();
                  audio.select(i, false);
                  setFocused(-1);
                }}
              >
                <button
                  className="number"
                  title={"朗讀第 " + (i + 1) + " 句"}
                  onClick={(e) => {
                    e.stopPropagation();
                    audio.play(i);
                  }}
                >
                  {i === audio.current ? (
                    <AudioLines size={18} />
                  ) : (
                    String(i + 1).padStart(2, "0")
                  )}
                </button>
                <div>
                  {parts.map(([str, ruby, wi, gi], j) => {
                    const gram = marks[2] && gi >= 0,
                      vocab = marks[1] && wi >= 0;
                    const note = gram
                      ? book.grammar[gi]
                      : vocab
                        ? book.words[wi]
                        : null;
                    const selected =
                      focused >= 0 && (tab ? gi : wi) === focused;
                    return (
                      <span
                        key={j}
                        className={
                          (gram ? "gram" : vocab ? "vocab" : "") +
                          (selected ? " chosen" : "")
                        }
                        title={note ? note[0] + " · " + note[3] : undefined}
                        onClick={
                          note
                            ? (e) => {
                                e.stopPropagation();
                                openNote(gram ? 1 : 0, gram ? gi : wi);
                              }
                            : undefined
                        }
                      >
                        {ruby && marks[0] ? (
                          <ruby>
                            {str}
                            <rt>{ruby}</rt>
                          </ruby>
                        ) : (
                          str
                        )}
                      </span>
                    );
                  })}
                  {showZh && book.zh?.[i] && (
                    <p className="translation" lang="zh-Hant">
                      {book.zh[i]}
                    </p>
                  )}
                </div>
              </div>
            ))}
            <button className="finish" onClick={complete} disabled={done}>
              <CheckCircle2 />
              {done ? "已完成閱讀" : "標為已讀"}
            </button>
          </section>
        </article>
        {drawer && (
          <button
            className="veil"
            onClick={() => setDrawer(false)}
            aria-label="收起筆記"
          />
        )}
        <aside className={"notes" + (drawer ? " show" : "")}>
          <div className="notehead">
            <h2>
              <NotebookPen />
              學習筆記
            </h2>
            <label className="select">
              {filter || "全部程度"}
              <ChevronDown />
              <select
                value={filter}
                aria-label="筆記程度"
                onChange={(e) => {
                  setFilter(e.target.value);
                  list.current?.scrollTo(0, 0);
                }}
              >
                <option value="">全部程度</option>
                {[5, 4, 3, 2, 1].map((n) => (
                  <option value={"N" + n} key={n}>
                    N{n}
                  </option>
                ))}
              </select>
            </label>
            <IconButton
              label="關閉筆記"
              style="mobile"
              onClick={() => setDrawer(false)}
            >
              <X />
            </IconButton>
          </div>
          <div className="tabs">
            {["生詞", "文法"].map((label, i) => (
              <button
                className={tab === i ? "selected" : ""}
                key={label}
                onClick={() => {
                  setTab(i);
                  setFocused(-1);
                  list.current?.scrollTo(0, 0);
                }}
              >
                {label}
                <span>
                  {
                    (i ? book.grammar : book.words).filter(
                      (n) => !filter || "N" + n[2] === filter,
                    ).length
                  }
                </span>
              </button>
            ))}
          </div>
          <div ref={list} className="entries">
            {notes.map(([term, kana, level, meaning], i) =>
              filter && "N" + level !== filter ? null : (
                <div
                  className={"entry" + (focused === i ? " focused" : "")}
                  id={"note-" + i}
                  key={i}
                >
                  <button onClick={() => jump(i)} title="前往例句">
                    <span className="term">
                      <b lang="ja">{term}</b>
                      <Level level={"N" + level} />
                    </span>
                    <span className="definition">
                      {kana && kana !== term && <span lang="ja">{kana}</span>}
                      {meaning}
                    </span>
                  </button>
                  {tab === 0 ? (
                    <IconButton
                      label={"朗讀 " + term}
                      onClick={() => audio.play(i, "word")}
                    >
                      <Volume2 />
                    </IconButton>
                  ) : (
                    <IconButton label={"查看 " + term} onClick={() => jump(i)}>
                      <ChevronRight />
                    </IconButton>
                  )}
                </div>
              ),
            )}
            {!notes.some((n) => !filter || "N" + n[2] === filter) && (
              <p className="empty">這篇沒有符合的{tab ? "文法" : "生詞"}</p>
            )}
          </div>
        </aside>
      </main>
      <button className="mobile pocket" onClick={() => setDrawer(true)}>
        <NotebookPen />
        筆記
      </button>
      <footer>
        {audio.error && <div role="alert">{audio.error}</div>}
        <div className="player wrap">
          <div className="voice">
            <button onClick={settings} title="朗讀設定">
              <span className="headphones">
                <Headphones />
              </span>
              <span>
                <strong>
                  {local ? "Mac 內建語音" : engine === "gemini" ? "Gemini 3.8 Flash" : "Google Chirp 3 HD"}
                  <ChevronDown />
                </strong>
                <small>
                  {narration.working ? "Gemini 處理中" : (local ? "本機" : "Aoede") + " · 日語"}
                  {reason ? " · " + reason : ""}
                  {audio.info.cached ? " · 快取" : ""}
                </small>
              </span>
            </button>
          </div>
          <div className="controls">
            <IconButton
              label="單句循環"
              active={looping}
              onClick={() => looping ? audio.stop() : audio.play(audio.current, "loop")}
            >
              <Repeat1 />
            </IconButton>
            <IconButton
              label="上一句"
              onClick={() => audio.play(audio.current - 1)}
              disabled={audio.current === 0}
            >
              <SkipBack fill="currentColor" />
            </IconButton>
            <IconButton
              style="play"
              label={
                busy
                  ? "取消載入"
                  : reading
                    ? "暫停"
                    : audio.state === "paused"
                      ? "繼續朗讀"
                      : "朗讀本句"
              }
              onClick={audio.main}
            >
              {busy ? (
                <LoaderCircle className="spin" />
              ) : reading ? (
                <Pause fill="currentColor" />
              ) : (
                <Play fill="currentColor" />
              )}
            </IconButton>
            <IconButton
              label="下一句"
              onClick={() => audio.play(audio.current + 1)}
              disabled={audio.current >= book.count - 1}
            >
              <SkipForward fill="currentColor" />
            </IconButton>
            <button
              className={"all" + (all ? " on" : "")}
              onClick={() => (all ? audio.stop() : audio.play(0, "all"))}
            >
              <ListMusic />
              {all ? "停止全文" : "全文朗讀"}
            </button>
          </div>
          <div className="position">
            <label className="select">
              {audio.speed
                .toFixed(audio.speed % 0.5 === 0 ? 1 : 2)
                .replace(/(\.\d)0$/, "$1")}
              ×<ChevronDown />
              <select
                aria-label="朗讀速度"
                onChange={(e) => audio.changeRate(Number(e.target.value))}
                value={audio.speed}
              >
                {[0.6, 0.75, 0.9, 1, 1.1, 1.25, 1.5].map((s) => (
                  <option key={s} value={s}>
                    {s}×
                  </option>
                ))}
              </select>
            </label>
            <span>
              <b>{audio.current + 1}</b> / {book.count} 句
            </span>
          </div>
        </div>
        <input
          type="range"
          min={1}
          max={book.count}
          value={audio.current + 1}
          aria-label="選擇句子"
          style={{
            background:
              "linear-gradient(to right,var(--red) " +
              ((audio.current + 1) / book.count) * 100 +
              "%,#e6e2da 0)",
          }}
          onChange={(e) => {
            audio.stop();
            audio.select(Number(e.target.value) - 1);
          }}
        />
      </footer>
    </>
  );
}

function Library({
  items,
  downloads,
  offline,
  narrationState,
  pick,
  title,
  saved,
  save,
  done,
}: {
  items: Summary[];
  downloads: Downloads;
  offline: boolean;
  narrationState: string;
  pick: (id: string) => void;
  title: string;
  saved: string[];
  save: (id: string) => void;
  done: string[];
}) {
  const [q, query] = useState(""),
    [level, setLevel] = useState(""),
    [source, setSource] = useState(""),
    [bilingual, setBilingual] = useState(false),
    [category, setCategory] = useState<"all" | "gemini" | "device">("all"),
    [page, setPage] = useState(0);
  const [recordings, setRecordings] = useState<Record<string, "ready" | "saved"> | null>();
  useEffect(() => {
    if (offline) return;
    let version = 0;
    function refresh() {
      const request = ++version;
      get<Record<string, "ready" | "saved">>("narrations")
        .then(data => { if (version === request) setRecordings(data); })
        .catch(() => { if (version === request) setRecordings(null); });
    }
    refresh();
    window.addEventListener("focus", refresh);
    return () => {
      version++;
      window.removeEventListener("focus", refresh);
    };
  }, [narrationState, offline]);
  const cachedOnly = !offline && category === "gemini";
  const cachedCount = items.filter(b => recordings?.[b.id]).length;
  const showTranslationFilter = items.some((b) => !b.translated);
  const hits = items.filter(
    (b) =>
      (!cachedOnly || recordings?.[b.id]) &&
      (category !== "device" || downloads[b.id]) &&
      (!bilingual || b.translated) &&
      (!level || level === b.level) &&
      (!source || source === b.source) &&
      (b.title + b.source).includes(q.trim()),
  );
  const today = new Date();
  const day = Math.floor(
    Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()) / 86400000,
  );
  const daily = hits.filter(
    (b) => level || b.level.startsWith("N5") || b.level.startsWith("N4"),
  );
  const pool = daily.length ? daily : hits;
  const pageSize = 24,
    last = Math.max(0, Math.ceil(hits.length / pageSize) - 1),
    current = Math.min(page, last);
  function step(n: number) {
    setPage(n);
    window.scrollTo(0, 0);
  }
  return (
    <main className="catalog wrap">
      <div className="catalog-title">
        <h1>
          {title}
          <small>{hits.length.toLocaleString()} 篇</small>
        </h1>
        {title === "文章庫" && pool.length > 0 && (
          <button
            className="daily"
            onClick={() => pick(pool[day % pool.length].id)}
          >
            <CalendarDays />
            今日一篇
          </button>
        )}
      </div>
      {!offline && <div className="library-category" role="group" aria-label="語音分類">
        <button aria-pressed={category === "all"} onClick={() => {
          setCategory("all");
          setPage(0);
        }}>
          {title === "文章庫" ? "全部文章" : "全部收藏"}
        </button>
        <button aria-pressed={cachedOnly} onClick={() => {
          setCategory("gemini");
          setPage(0);
        }}>
          <AudioLines aria-hidden="true" />
          Gemini 已快取
          {recordings && <span>{cachedCount}</span>}
        </button>
        {!!Object.keys(downloads).length && (
          <button aria-pressed={category === "device"} onClick={() => {
            setCategory("device");
            setPage(0);
          }}><Download aria-hidden="true" />已下載</button>
        )}
      </div>}
      <div className="filters">
        <label>
          <Search />
          <input
            type="search"
            placeholder="搜尋篇名、來源"
            value={q}
            onChange={(e) => {
              query(e.target.value);
              setPage(0);
            }}
          />
        </label>
        <select
          aria-label="文章程度"
          value={level}
          onChange={(e) => {
            setLevel(e.target.value);
            setPage(0);
          }}
        >
          <option value="">全部程度</option>
          {levels.map((l) => (
            <option key={l}>{l}</option>
          ))}
        </select>
        <select
          aria-label="文章來源"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            setPage(0);
          }}
        >
          <option value="">所有來源</option>
          {[...new Set(items.map((b) => b.source))].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </div>
      {showTranslationFilter && (
        <button
          className="translate only-zh"
          aria-pressed={bilingual}
          onClick={() => {
            setBilingual(!bilingual);
            setPage(0);
          }}
        >
          <Languages aria-hidden="true" />
          只看有中文翻譯的文章
        </button>
      )}
      <div className="grid">
        {hits.slice(current * pageSize, (current + 1) * pageSize).map((b) => (
          <div key={b.id} className="tile">
            <button onClick={() => pick(b.id)}>
              <span>
                <Level level={b.level} />
                {b.source.split("（")[0]}
              </span>
              <b lang="ja">{b.title}</b>
              <span>
                {b.count} 句 · {Math.ceil(b.chars / 225)} 分鐘
                {downloads[b.id] && <em><Download aria-hidden="true" />
                  {downloads[b.id].starts ? "含錄音" : "已下載"}</em>}
                {!offline && recordings?.[b.id] && !downloads[b.id]?.starts && (
                  <em title={recordings[b.id] === "ready" ? "Gemini 已快取" : "已有 Gemini 原檔，請在朗讀設定重新切句"}>
                    <AudioLines aria-hidden="true" />
                    {recordings[b.id] === "ready" ? "Gemini" : "待切句"}
                  </em>
                )}
                {showTranslationFilter && b.translated && (
                  <Languages size={15} aria-label="有中文翻譯" />
                )}
                {done.includes(b.id) && (
                  <em>
                    <Check />
                    已讀
                  </em>
                )}
              </span>
            </button>
            <IconButton
              label={saved.includes(b.id) ? "取消收藏" : "收藏文章"}
              active={saved.includes(b.id)}
              onClick={() => save(b.id)}
            >
              <Bookmark fill={saved.includes(b.id) ? "currentColor" : "none"} />
            </IconButton>
          </div>
        ))}
      </div>
      {hits.length === 0 && (
        <div className="empty">
          {cachedOnly && recordings === undefined ? "正在讀取 Gemini 快取…"
            : cachedOnly && recordings === null ? "無法讀取 Gemini 快取，請重新整理。"
            : cachedOnly && cachedCount === 0 ? "這裡還沒有 Gemini 錄音。可在文章的「朗讀設定」中生成。"
            : items.length ? "沒有符合條件的文章"
            : "點選文章的書籤，即可收藏在這裡。"}
        </div>
      )}
      {last > 0 && (
        <div className="pages">
          <IconButton
            label="上一頁"
            disabled={current === 0}
            onClick={() => step(current - 1)}
          >
            <ChevronLeft />
          </IconButton>
          {current + 1} / {last + 1}
          <IconButton
            label="下一頁"
            disabled={current === last}
            onClick={() => step(current + 1)}
          >
            <ChevronRight />
          </IconButton>
        </div>
      )}
    </main>
  );
}
function GeminiUsage({ usage }: { usage: Voice["gemini"] }) {
  const { reason, estimated_usd: spent, budget_usd: limit, reserved_usd: held } = usage;
  const money = (value: number) =>
    "US$" + value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 6 });
  const total = (spent ?? 0) + (held ?? 0);
  return (
    <section className="gemini-usage" aria-label="Gemini 費用">
      <strong>Gemini · 本站累計估算</strong>
      {spent !== null && limit !== null && (
        <>
          <div>
            {money(spent)}{held ? ` ＋ 預留 ${money(held)}` : ""}
            {limit > 0 && <span>預算 {money(limit)}</span>}
          </div>
          {limit > 0 && (
            <progress aria-label="Gemini 預算使用量" max={limit} value={Math.min(total, limit)} />
          )}
        </>
      )}
      <small>
        {usage.auth === "key" && "已讀取 Agent API 金鑰。請確認服務帳戶有 aiplatform.endpoints.predict 權限。"}
        {reason === "setup" && (usage.auth === "none"
          ? "請在 .env 設定 GOOGLE_AGENT_API_KEY 或專案與 ADC，再設定 Gemini 預算。"
          : "付費朗讀已關閉。確認費用與權限後再設定 GEMINI_TTS_BUDGET_USD。")}
        {reason === "usage" && "無法讀取 Gemini 用量，已暫停新增合成。"}
        {reason === "config" && "請檢查 .env 的 GEMINI_TTS_BUDGET_USD。"}
        {reason === "budget" && "剩餘預算不足以預留下一次請求，已暫停新增合成。"}
        {!reason && `每次最多先預留 ${money(usage.per_request_usd)}，依回傳用量結算。`}
      </small>
      <small>
        估算未扣除優惠。2026 年 11 月 16 日起申請試用或升級的帳戶，US$300 迎新金無法抵扣 Gemini 平台費用。
      </small>
      <small>
        <a href="https://console.cloud.google.com/billing/credits" target="_blank" rel="noreferrer">查餘額與適用範圍 ↗</a>
        {" · "}<a href="https://console.cloud.google.com/billing/budgets" target="_blank" rel="noreferrer">預算通知 ↗</a>
      </small>
    </section>
  );
}

function App() {
  const [page, setPage] = useState(0),
    [items, setItems] = useState<Summary[]>([]);
  const [id, choose] = persist("article", ""),
    [saved, setSaved] = persist<string[]>("saved", []),
    [done, setDone] = persist<string[]>("done", []);
  const [book, update] = useState<Article>(),
    [engine, setEngine] = persist<Engine>("engine", "auto");
  const [connection, setConnection] = useState<"loading" | "online" | "offline" | "reconnecting">(
    navigator.onLine ? "loading" : "offline",
  );
  const offline = connection === "offline" || connection === "reconnecting";
  const [pinned, pinPlayback] = useState(""),
    [voice, setVoice] = useState<Voice>();
  const downloads = useDownloads();
  const localBooks = Object.values(downloads.items).map(entry => entry.book);
  const library = offline ? localBooks : items;
  const activeId = offline && !downloads.items[id] ? localBooks[0]?.id || "" : id;
  const local = downloads.items[activeId];
  // Keep the current recording and its sentence timeline together until playback stops.
  const playOffline = offline || (!!local && pinned === activeId);
  const article = playOffline ? local?.book : book?.id === id ? book : undefined;
  const dialog = useRef<HTMLDialogElement>(null);
  const job = useNarration(activeId, offline);
  const outdated = useMemo(() => !!local && !!article && local.book !== article &&
    JSON.stringify(local.book) !== JSON.stringify(article), [article, local]);
  const recorded = !outdated && !!local?.starts;
  const narration = recorded
    ? { ...job, state: "ready" as const, starts: local.starts, working: false }
    : offline ? { ...job, state: "offline" as const, starts: undefined, working: false } : job;
  const prepared = narration.state === "ready";
  const [override, setOverride] = useState("");
  const preference = recorded && (playOffline || override !== activeId) ? "gemini" : engine;
  const playback = preference === "gemini" && !prepared ? "mac" : preference;
  useEffect(() => {
    const lost = () => setConnection("offline");
    const restore = () => setConnection(current => current === "offline" ? "reconnecting" : current);
    window.addEventListener("offline", lost);
    window.addEventListener("online", restore);
    return () => {
      window.removeEventListener("offline", lost);
      window.removeEventListener("online", restore);
    };
  }, []);
  useEffect(() => {
    if (connection !== "loading" && connection !== "reconnecting") return;
    let live = true;
    get<Summary[]>("articles", AbortSignal.timeout(5000))
      .then((data) => {
        if (!live) return;
        setItems(data);
        if (connection === "reconnecting" && local) {
          choose(activeId);
          update(local.book);
        } else if (!data.some((a) => a.id === id)) choose(data[0].id);
        setConnection("online");
      })
      .catch(() => { if (live) setConnection("offline"); });
    return () => { live = false; };
  }, [connection, activeId, id, local]);
  useEffect(() => {
    if (offline || !id || !items.some(item => item.id === id)) return;
    let live = true;
    get<Article>("articles/" + id, AbortSignal.timeout(5000))
      .then((data) => {
        if (live) update(data);
      })
      .catch(() => {
        if (live) setConnection("offline");
      });
    return () => {
      live = false;
    };
  }, [id, items, offline]);
  function nav(i: number) {
    setPage(i);
    window.scrollTo(0, 0);
  }
  function save(uid: string) {
    setSaved(toggle(saved, uid));
  }
  function settings() {
    dialog.current?.showModal();
    if (offline) return;
    void narration.refresh();
    const refresh = () => get<Voice>("voice").then(setVoice).catch(() => setVoice(undefined));
    void refresh();
    const timer = window.setInterval(refresh, 5000);
    dialog.current?.addEventListener("close", () => window.clearInterval(timer), { once: true });
  }
  const titles = ["閱讀練習", "文章庫", "我的收藏"];
  const engines = [
    ["auto", "Google Chirp 3 HD 優先", "Aoede · 無法連線或達用量上限時改用 Mac"],
    ["gemini", "Gemini 3.8 Flash TTS", prepared
      ? "整篇與逐句音檔已就緒 · 生詞使用 Mac"
      : "完成本篇語音處理後才能選用"],
    ["mac", "僅用 Mac 內建語音", (voice?.local || "Kyoko") + " · 本機離線朗讀"],
  ] as const;
  return (
    <>
      <header>
        <div className="wrap top">
          <button className="brand" onClick={() => nav(0)}>
            <img src="/logo.svg" alt="" />
            日和文庫
          </button>
          <nav>
            {[BookOpen, LibraryBig, Bookmark].map((Icon, i) => (
              <button
                key={i}
                onClick={() => nav(i)}
                className={page === i ? "active" : ""}
              >
                <Icon />
                {titles[i]}
              </button>
            ))}
          </nav>
          <div className="actions">
            <span>
              <BookOpenCheck />
              已讀 {done.length} 篇
            </span>
            <i />
            <IconButton label="朗讀設定" onClick={settings}>
              <Settings2 />
            </IconButton>
          </div>
        </div>
      </header>
      {offline && <div className="offline-status">
        <WifiOff /> 離線閱讀 · {localBooks.length} 篇
        <button disabled={connection === "reconnecting"} onClick={() => setConnection("reconnecting")}>
          {connection === "reconnecting" ? "連線中…" : "重新連線"}
        </button>
      </div>}
      {offline && !localBooks.length ? (
        <div className="empty">{downloads.error || (downloads.loaded
          ? "此裝置還沒有下載文章。請先連線到 Mac，在文章上方選擇下載。"
          : "正在讀取下載的文章…")}</div>
      ) : page !== 0 ? (
        <Library
          key={page}
          offline={offline}
          downloads={downloads.items}
          narrationState={narration.state}
          items={page === 1 ? library : library.filter((b) => saved.includes(b.id))}
          title={titles[page]}
          saved={saved}
          save={save}
          done={done}
          pick={(uid) => {
            choose(uid);
            nav(0);
          }}
        />
      ) : article ? (
        <Paper
          key={activeId}
          book={article}
          outdated={outdated}
          offline={playOffline}
          pinPlayback={pinPlayback}
          downloads={downloads}
          saved={saved.includes(activeId)}
          save={() => save(activeId)}
          done={done.includes(activeId)}
          complete={() =>
            setDone((old) => (old.includes(activeId) ? old : [...old, activeId]))
          }
          engine={preference}
          narration={narration}
          settings={settings}
        />
      ) : (
        <div className="empty">
          <LoaderCircle className="spin" />
        </div>
      )}
      <dialog
        ref={dialog}
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current?.close();
        }}
      >
        <div className="preferences">
          <div>
            <h2>
              <Headphones />
              朗讀設定
            </h2>
            <IconButton
              label="關閉設定"
              onClick={() => dialog.current?.close()}
            >
              <X />
            </IconButton>
          </div>
          {engines.map(([v, title, detail]) => (
            <button
              className={playback === v ? "picked" : ""}
              aria-pressed={playback === v}
              disabled={(v === "gemini" && !prepared) || (offline && recorded)}
              key={v}
              onClick={() => {
                if (v !== playback) pinPlayback("");
                setOverride(recorded ? activeId : "");
                setEngine(v);
              }}
            >
              <span>
                {title}
                <small>{detail}</small>
              </span>
              {playback === v && <Check />}
            </button>
          ))}
          {!offline && article && <PrepareStory title={article.title} job={narration} />}
          {!offline && voice?.gemini && <GeminiUsage usage={voice.gemini} />}
          {!offline && voice && (
            <p>
              {voice.limit === null
                ? "請將 CHIRP_MONTHLY_LIMIT 設為整數並重啟後端。"
                : voice.used === null
                  ? "無法讀取本月用量，已暫停新的 Google 朗讀請求。"
                  : `Chirp 本月已預留 ${voice.used.toLocaleString()} / ${voice.limit.toLocaleString()} 字元。`}
              快取音檔可重播。
            </p>
          )}
          <p>
            {offline ? "離線時只播放已存在這台裝置上的錄音。" : "兩種雲端語音會將朗讀內容送至 Google。Mac 語音需要連線到這台 Mac。"}
            {!downloads.supported && " 手機離線下載請使用 HTTPS 版網站。"}
          </p>
        </div>
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
