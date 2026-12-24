import { useEffect, useState } from "react";

export type Summary = {
  id: string;
  title: string;
  source: string;
  url: string;
  level: string;
  count: number;
  chars: number;
  translated?: boolean;
};
export type Note = [
  term: string,
  reading: string,
  level: number,
  meaning: string,
];
export type Article = Summary & {
  lines: string[];
  zh: string[];
  parts: [string, string, number, number][][];
  words: Note[];
  grammar: Note[];
};
export type Voice = {
  cloud: string;
  local: string;
  limit: number | null;
  used: number | null;
  gemini: {
    auth: "key" | "adc" | "none";
    reason: "" | "setup" | "config" | "usage" | "budget";
    budget_usd: number | null;
    estimated_usd: number | null;
    reserved_usd: number | null;
    per_request_usd: number;
  };
};
export type Engine = "auto" | "gemini" | "mac";
export const levels = [5, 4, 3, 2, 1].flatMap((n) =>
  ["前", "後"].map((p) => "N" + n + p),
);

export function persist<T>(key: string, initial: T) {
  const [value, set] = useState<T>(
    () =>
      JSON.parse(localStorage.getItem("hiyori." + key) ?? "null") ?? initial,
  );
  useEffect(
    () => localStorage.setItem("hiyori." + key, JSON.stringify(value)),
    [value, key],
  );
  return [value, set] as const;
}
export function toggle(items: string[], key: string) {
  return items.includes(key)
    ? items.filter((id) => id !== key)
    : [...items, key];
}
export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch("/api/" + path, { signal });
  if (!r.ok) throw Error("讀取失敗");
  return r.json();
}
