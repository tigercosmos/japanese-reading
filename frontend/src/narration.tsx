import { useCallback, useEffect, useRef, useState } from "react";
import { AudioLines, LoaderCircle } from "lucide-react";

type Narration = {
  state: "loading" | "idle" | "blocked" | "busy" | "generating" | "splitting" | "ready" | "offline";
  reason?: string;
  saved?: boolean;
  starts?: number[];
};

const loading: Narration = { state: "loading" };

export function useNarration(id: string, disconnected = false) {
  const [result, setResult] = useState<{ id: string; data: Narration }>();
  const version = useRef(0);
  const current = result?.id === id ? result.data : loading;
  const working = current.state === "generating" || current.state === "splitting";
  const refresh = useCallback(async (prepare = false, regenerate = false) => {
    if (!id || disconnected) return;
    const request = ++version.current;
    const reuse = prepare && current.saved && !regenerate;
    if (prepare) setResult({ id, data: { state: reuse ? "splitting" : "generating" } });
    try {
      const query = regenerate ? "?regenerate=true" : reuse ? "?reuse_only=true" : "";
      const response = await fetch("/api/narration/" + id + query, {
        method: prepare ? "POST" : "GET",
        cache: "no-store",
      });
      if (!response.ok) throw Error();
      const data: Narration = await response.json();
      if (request === version.current) setResult({ id, data });
    } catch {
      if (request === version.current) setResult({ id, data: { state: "offline" } });
    }
  }, [id, current.saved, disconnected]);

  useEffect(() => {
    if (disconnected) return;
    if (current.state === "loading") void refresh();
    if (working || current.state === "busy" || current.state === "offline") {
      const timer = window.setTimeout(() => void refresh(), 2000);
      return () => window.clearTimeout(timer);
    }
  }, [current, refresh, working, id, disconnected]);

  return { ...current, working, refresh };
}

const messages: Record<string, string> = {
  permission: "Google 未授權，請檢查金鑰與權限。",
  offline: "連線失敗或逾時。重試可能再次計費。",
  quota: "Google 配額已滿，請稍後再試。",
  rejected: "Google 拒絕這次合成，請檢查文章長度。",
  length: "這篇超出單次生成長度，請改用其他語音。",
  incomplete: "Google 未回傳完整音檔，請改用其他語音。",
  unavailable: "找不到專案或模型。",
  usage: "無法確認用量，已停止合成。",
  storage: "無法寫入音檔，請檢查磁碟空間。",
  missing: "找不到原始音檔，已停止切句。重新生成會計費。",
  split: "無法可靠切句，已保留原檔。可重試切句或改用其他語音。",
  decode: "無法解碼完整錄音。可改用其他語音，或付費重新生成。",
  timeout: "解碼逾時，請稍後重新切句。",
  unexpected: "處理中斷，請檢查用量與本機服務。",
  budget: "剩餘預算不足以生成新音檔。",
  setup: "請先設定 Gemini 憑證和預算。",
  config: "請檢查 Gemini 預算設定。",
};

export function PrepareStory({ title, job }: {
  title: string;
  job: ReturnType<typeof useNarration>;
}) {
  const { state, reason, saved, working, refresh } = job;
  if (state === "ready") return null;
  const status = {
    loading: "正在檢查本篇音檔…",
    offline: "無法連上本機服務，正在重試…",
    idle: saved ? "可從完整音檔重新切句，不會再次計費。" : "Google 一次朗讀整篇日文，按用量計費。音檔會在 Mac 上切成單句。",
    blocked: "暫時無法生成。",
    busy: "另一篇故事處理中，請稍候。",
    generating: "正在生成整篇語音，可關閉設定繼續閱讀。",
    splitting: "正在切割逐句音檔…",
  }[state];
  return (
    <section className="prepare-story">
      <strong lang="ja">{title}</strong>
      <small role="status">{reason ? messages[reason] || status : status}</small>
      <button disabled={state !== "idle"} onClick={() => void refresh(true)}>
        {working ? <LoaderCircle className="spin" /> : <AudioLines />}
        {working ? "處理中" : saved ? "重新切句" : "用 Gemini 處理整篇故事"}
      </button>
      {saved && (reason === "split" || reason === "decode") && (
        <button onClick={() => {
          if (window.confirm("重新將整篇故事送至 Google 會再次計費。確定要重新生成嗎？"))
            void refresh(true, true);
        }}>
          重新生成整篇語音（另計費）
        </button>
      )}
    </section>
  );
}
