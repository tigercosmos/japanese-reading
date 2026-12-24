import { mockTranslations } from "./article";
import { silentClip } from "./clip";
import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("h1")).toHaveText("まねきねこ");
});

test("library filtering, article persistence, reading notes and bookmarks", async ({
  page,
}) => {
  await page.getByRole("button", { name: "收藏文章" }).click();
  await page.getByText("我的收藏", { exact: true }).click();
  await expect(page.locator(".tile")).toHaveCount(1);
  await page.locator("nav").getByText("文章庫").click();
  await page.getByLabel("文章程度").selectOption("N5後");
  await page.getByRole("searchbox").fill("おおきなかぶ");
  await expect(page.locator(".tile")).toHaveCount(1);
  await page.locator(".tile b").click();
  await expect(page.locator("h1")).toHaveText("おおきなかぶ");
  await page.getByRole("switch", { name: "振假名" }).click();
  await expect(page.locator("ruby")).toHaveCount(0);
  await page.locator(".gram").first().click();
  await expect(page.locator(".tabs .selected")).toContainText("文法");
  await expect(page.locator(".entry.focused")).toHaveCount(1);
  await page.locator(".tabs button").first().click();
  await page.getByLabel("筆記程度").selectOption("N5");
  await expect(page.locator(".entry .level:not(.n5)")).toHaveCount(0);
  await page.locator(".finish").click();
  await page.reload();
  await expect(page.locator("h1")).toHaveText("おおきなかぶ");
  await expect(page.locator(".finish")).toBeDisabled();
  await expect(page.locator(".actions")).toContainText("已讀 1 篇");
});

test("kana verb stems open dictionary notes separately from their endings", async ({ page }) => {
  const line = page.locator("#line-5");
  await expect(line.locator(".vocab")).toHaveCount(7);
  for (const [surface, term] of [["ならし", "鳴らす"], ["ひざ", "膝"], ["すりより", "擦り寄る"]]) {
    await line.locator(".vocab").filter({ hasText: surface }).click();
    await expect(page.locator(".entry.focused b")).toHaveText(term);
  }
  await line.getByText("て", { exact: true }).click();
  await expect(page.locator(".entry.focused b")).toHaveText("動詞て形（連接）");
});

test("Gemini library category includes cached stories and supports search", async ({ page }) => {
  const [first, second] = await (await page.request.get("/api/articles")).json();
  await page.route("**/api/narrations", route => route.fulfill({
    json: { [first.id]: "ready", [second.id]: "saved" },
  }));
  await page.locator("nav").getByText("文章庫").click();
  const cached = page.getByRole("button", { name: /Gemini 已快取/ });
  await expect(cached).toContainText("2");
  await cached.click();
  await expect(page.locator(".tile b")).toHaveText([first.title, second.title]);
  await expect(page.locator(".tile").last()).toContainText("待切句");
  await page.getByRole("searchbox").fill(second.title);
  await expect(page.locator(".tile b")).toHaveText([second.title]);
  await page.getByRole("searchbox").clear();
  await page.setViewportSize({ width: 320, height: 740 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  await page.getByRole("button", { name: "全部文章" }).click();
  await expect(page.locator(".tile")).toHaveCount(24);
});

test("mobile layout and jump between a word and its sentence", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(page.locator("ruby").first()).toBeVisible();
  await page.locator(".vocab").first().click();
  await expect(page.locator(".notes")).toBeVisible();
  await page.locator(".entry button").first().click();
  await expect(page.locator(".notes")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
  await page.locator("nav").getByText("文章庫").click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
});

test("reading controls stay reachable while scrolling on phones and desktop", async ({ page }) => {
  await mockTranslations(page);
  await page.reload();
  const tools = page.locator(".tools");
  const translate = tools.getByRole("button", { name: "翻譯", exact: true });
  const controls = [
    tools.getByRole("switch", { name: "振假名", exact: true }),
    tools.getByRole("switch", { name: "生詞", exact: true }),
    tools.getByRole("switch", { name: "文法", exact: true }),
    translate,
    tools.getByRole("button", { name: "縮小文字", exact: true }),
    tools.getByRole("button", { name: "放大文字", exact: true }),
  ];
  const top = () => tools.evaluate(el => el.getBoundingClientRect().top);
  for (const width of [320, 390, 820, 821, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    await page.locator("#line-12").evaluate(el => el.scrollIntoView({ block: "center" }));
    const offset = width <= 820 ? 0 : await page.locator("header").evaluate(
      el => el.getBoundingClientRect().bottom,
    );
    await expect.poll(top).toBe(offset);
    for (const control of controls) {
      await expect(control).toBeInViewport({ ratio: 1 });
      await expect(control).toBeEnabled();
    }
    await translate.click();
    await expect(translate).toHaveAttribute("aria-pressed", "true");
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect.poll(top).toBe(offset);
    await tools.getByRole("switch", { name: "振假名" }).click();
    await expect(page.locator("ruby")).toHaveCount(0);
    await tools.getByRole("switch", { name: "振假名" }).click();
    await translate.click();
  }
});

test("playback keeps the sentence visible between the toolbar and player", async ({ page }) => {
  await page.route("**/api/audio/**", route => route.fulfill({
    contentType: "audio/wav", body: silentClip(16000),
  }));
  const line = page.locator("#line-7");
  const placement = () => line.evaluate(el => {
    const rect = el.getBoundingClientRect();
    const top = document.querySelector(".tools")!.getBoundingClientRect().bottom;
    const bottom = document.querySelector("footer")!.getBoundingClientRect().top;
    return { above: rect.top - top, below: bottom - rect.bottom };
  });
  for (const [width, height] of [[1280, 850], [844, 356], [844, 320]]) {
    await page.setViewportSize({ width, height });
    await line.evaluate(el => {
      el.click();
      el.scrollIntoView({ block: "start" });
      const tools = document.querySelector(".tools")!.getBoundingClientRect();
      window.scrollBy(0, -(tools.top + tools.height / 2));
    });
    expect((await placement()).above).toBeLessThan(0);
    await page.getByRole("button", { name: "朗讀本句" }).click();
    await expect.poll(async () => {
      const { above, below } = await placement();
      const fits = above + below >= 0;
      return fits ? Math.abs(above - below) : Math.abs(above);
    }).toBeLessThan(1);
  }
});

test("Mac voice generates and reuses audio for sentence playback", async ({
  page,
}) => {
  await page.getByRole("button", { name: "朗讀設定", exact: true }).click();
  await page.getByText("僅用 Mac 內建語音").click();
  await page.getByLabel("關閉設定").click();
  for (const name of [
    "朗讀本句",
    "單句循環",
    "下一句",
    "上一句",
    "朗讀 昔々",
  ]) {
    const response = page.waitForResponse((r) =>
      r.url().includes("/api/audio/"),
    );
    await page.getByRole("button", { name, exact: true }).click();
    const r = await response;
    expect(r.status()).toBe(200);
    expect(r.headers()["x-engine"]).toBe("mac");
    expect((await r.body()).subarray(0, 4).toString()).toBe("RIFF");
    if (name === "單句循環" || name === "上一句")
      expect(r.headers()["x-cached"]).toBe("1");
    await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
    if (name === "朗讀本句") {
      await page.getByLabel("暫停", { exact: true }).click();
      await page.getByLabel("繼續朗讀").click();
    }
  }
  await expect(page.locator(".position span")).toHaveText("1 / 26 句");
});

test("single sentence loop replays one clip until stopped or switched", async ({ page }) => {
  const positions: string[] = [];
  await page.route("**/api/audio/**", route => {
    positions.push(new URL(route.request().url()).pathname);
    return route.fulfill({ body: silentClip(1600), contentType: "audio/wav" });
  });
  await page.evaluate(() => {
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function () {
      this.onseeked = () => {
        document.body.dataset.rewinds = String(Number(document.body.dataset.rewinds || 0) + 1);
      };
      return play.call(this);
    };
  });
  const rewinds = () => page.evaluate(() => Number(document.body.dataset.rewinds || 0));
  const loop = page.getByRole("button", { name: "單句循環" });
  await loop.click();
  await expect.poll(rewinds, { timeout: 3000 }).toBeGreaterThanOrEqual(2);
  await expect(loop).toHaveAttribute("aria-pressed", "true");
  await page.getByLabel("暫停", { exact: true }).click();
  const paused = await rewinds();
  await page.getByLabel("繼續朗讀").click();
  await expect.poll(rewinds).toBeGreaterThan(paused);
  await expect(page.locator(".position span")).toHaveText("1 / 26 句");
  expect(positions).toHaveLength(1);
  await loop.click();
  await expect(loop).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByLabel("朗讀本句", { exact: true })).toBeVisible();
  await loop.click();
  await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  await page.getByLabel("下一句", { exact: true }).click();
  await expect(loop).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByLabel("朗讀本句", { exact: true })).toBeVisible();
  expect(positions.map(path => path.split("/").pop())).toEqual(["0", "0", "1"]);
});

test("holding an arrow requests just one sentence", async ({ page }) => {
  const requests: string[] = [];
  await page.route("**/api/audio/**", async (route) => {
    requests.push(new URL(route.request().url()).pathname);
    await route.fulfill({ body: silentClip(), contentType: "audio/wav" });
  });
  for (let i = 0; i < 4; i++) await page.keyboard.down("ArrowRight");
  await page.keyboard.up("ArrowRight");
  await expect(page.locator(".position span")).toHaveText("2 / 26 句");
  await expect.poll(() => requests.length).toBe(1);
  expect(requests[0]).toMatch(/sentence\/1$/);
});

test("broken cloud audio falls back to Mac once", async ({ page }) => {
  const engines: string[] = [];
  await page.route("**/api/audio/**", async (route) => {
    const engine = new URL(route.request().url()).searchParams.get("engine")!;
    engines.push(engine);
    const local = engine === "mac";
    await route.fulfill({
      body: local ? silentClip() : Buffer.from("bad audio"),
      contentType: local ? "audio/wav" : "audio/mpeg",
      headers: { "X-Engine": local ? "mac" : "chirp" },
    });
  });
  await page.getByRole("button", { name: "朗讀本句", exact: true }).click();
  await expect(page.locator(".voice")).toContainText("雲端音檔無法播放");
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(engines).toEqual(["auto", "mac"]);
  await page.getByRole("button", { name: "單句循環" }).click();
  await expect.poll(() => engines.slice()).toEqual(["auto", "mac", "mac"]);
});

test("stopping full reading cancels the outstanding preload", async ({ page }) => {
  const positions: number[] = [];
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/audio/**", async (route) => {
    const n = Number(new URL(route.request().url()).pathname.split("/").pop());
    positions.push(n);
    if (n === 1) await pending;
    await route.fulfill({ body: silentClip(), contentType: "audio/wav" });
  });
  const cancelled = page.waitForEvent("requestfailed", {
    predicate: (r) => r.url().includes("/sentence/1?"), timeout: 4000,
  });
  await page.getByText("全文朗讀", { exact: true }).click();
  await expect.poll(() => positions.length).toBe(2);
  try {
    await page.getByText("停止全文", { exact: true }).click();
    await cancelled;
  } finally {
    release();
  }
  await expect(page.getByText("全文朗讀", { exact: true })).toBeVisible();
  expect(positions).toEqual([0, 1]);
});

test("full reading plays each sentence once in order and stops", async ({
  page,
}) => {
  const nums: number[] = [];
  const wav = silentClip();
  await page.route("**/api/audio/**", (route) => {
    nums.push(Number(new URL(route.request().url()).pathname.split("/").pop()));
    return route.fulfill({
      body: wav,
      contentType: "audio/wav",
      headers: { "X-Engine": "chirp" },
    });
  });
  await page.getByText("全文朗讀", { exact: true }).click();
  await expect(page.locator(".finish")).toBeDisabled({ timeout: 18000 });
  expect(nums).toEqual(Array.from({ length: 26 }, (_, i) => i));
  await expect(page.locator(".position span")).toHaveText("26 / 26 句");
});

test("Traditional Chinese follows each sentence and keeps its display preference", async ({ page }) => {
  const labels = await mockTranslations(page);
  await page.reload();
  const toggle = page.getByRole("button", { name: "翻譯", exact: true });
  const translations = page.locator('.line .translation[lang="zh-Hant"]');
  await expect(toggle).toHaveAttribute("aria-pressed", "false");
  await expect(translations).toHaveCount(0);
  await toggle.click();
  await expect(translations).toHaveCount(26);
  await expect(translations).toHaveText(labels);
  await expect(page.locator(".line.active")).toHaveId("line-0");
  for (const width of [1280, 768, 390, 375, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(toggle).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    expect(await page.locator(".line").first().evaluate((line) => {
      const jp = line.querySelector("div > span:last-of-type")!;
      const zh = line.querySelector("p")!;
      return zh.getBoundingClientRect().top >= jp.getBoundingClientRect().bottom &&
        getComputedStyle(zh).color !== getComputedStyle(jp).color;
    })).toBeTruthy();
  }
  await page.reload();
  await expect(toggle).toHaveAttribute("aria-pressed", "true");
  await expect(translations).toHaveCount(26);
  await page.getByRole("switch", {name: "振假名"}).click();
  await expect(translations).toHaveCount(26);
  await toggle.click();
  await expect(translations).toHaveCount(0);
});

test("Gemini shows a separate local budget, persists and requests the selected engine", async ({ page }) => {
  const sources: string[] = [];
  await page.route("**/api/narration/*", (route) => route.fulfill({
    json: { state: "ready", starts: Array.from({ length: 26 }, (_, i) => i) },
  }));
  await page.route("**/api/voice", (route) => route.fulfill({
    json: {
      local: "Kyoko", used: 247, limit: 950000,
      gemini: {
        reason: "", estimated_usd: 0.00182, reserved_usd: 0.303104,
        budget_usd: 1, per_request_usd: 0.303104,
      },
    },
  }));
  await page.route("**/api/audio/**", (route) => {
    sources.push(new URL(route.request().url()).searchParams.get("engine")!);
    return route.fulfill({
      body: silentClip(), contentType: "audio/wav",
      headers: { "X-Engine": "gemini", "X-Cached": "1" },
    });
  });
  await page.getByRole("button", { name: "朗讀設定", exact: true }).click();
  const usage = page.getByRole("region", { name: "Gemini 費用" });
  await expect(usage).toContainText("US$0.00182");
  await expect(usage).toContainText("預留 US$0.303104");
  await expect(usage.getByRole("progressbar")).toHaveAttribute("max", "1");
  await expect(usage.getByRole("link", { name: /查餘額/ })).toHaveAttribute(
    "href", "https://console.cloud.google.com/billing/credits",
  );
  await page.getByRole("button", { name: /Gemini 3.8 Flash TTS/ }).click();
  await page.getByLabel("關閉設定").click();
  await page.reload();
  await expect(page.locator(".voice")).toContainText("Gemini 3.8 Flash");
  await page.getByRole("button", { name: "朗讀本句", exact: true }).click();
  await expect(page.locator(".voice")).toContainText("快取");
  expect(sources).toEqual(["gemini"]);
  await page.setViewportSize({ width: 320, height: 680 });
  await page.getByRole("button", { name: "朗讀設定", exact: true }).click();
  await expect(usage).toBeVisible();
  expect(await page.locator("dialog").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
});

test("Gemini prepares once, locks until split, and plays the continuous recording", async ({ page }) => {
  const requests: string[] = [];
  let stage = "idle";
  let count = 0;
  await page.route("**/api/narration/*", (route) => {
    if (route.request().method() === "POST") {
      count++;
      stage = "generating";
    }
    return route.fulfill({ json: {
      state: stage, starts: stage === "ready" ? Array.from({length: 26}, (_, i) => i / 10) : undefined,
    } });
  });
  await page.route("**/api/audio/**", (route) => {
    requests.push(route.request().url().split("/").slice(-2).join("/"));
    return route.fulfill({ body: silentClip(20800), contentType: "audio/wav",
      headers: { "X-Engine": "gemini", "X-Cached": "1" } });
  });
  await page.evaluate(() => localStorage.setItem("hiyori.engine", JSON.stringify("gemini")));
  await page.reload();
  const settings = page.getByRole("button", { name: "朗讀設定", exact: true });
  const choice = page.getByRole("button", { name: /Gemini 3.8 Flash TTS/ });
  await expect(page.locator(".voice")).toContainText("Mac");
  await settings.click();
  await expect(choice).toBeDisabled();
  await page.getByRole("button", { name: "用 Gemini 處理整篇故事" }).click();
  await expect.poll(() => count).toBe(1);
  await expect(choice).toBeDisabled();
  await expect(page.locator(".prepare-story button")).toBeDisabled();
  stage = "splitting";
  await page.reload();
  await settings.click();
  await expect(page.locator(".prepare-story")).toContainText("正在切割");
  await expect(choice).toBeDisabled();
  stage = "ready";
  await expect(choice).toBeEnabled();
  await choice.click();
  await page.getByLabel("關閉設定").click();
  await page.getByText("全文朗讀", { exact: true }).click();
  await expect(page.locator(".position span")).not.toHaveText("1 / 26 句");
  await page.getByLabel("暫停", { exact: true }).click();
  await expect(page.locator(".finish")).toBeEnabled();
  await page.getByLabel("繼續朗讀").click();
  await expect(page.locator(".finish")).toBeDisabled();
  await expect(page.locator(".position span")).toHaveText("26 / 26 句");
  await page.getByRole("button", { name: "上一句" }).click();
  await expect.poll(() => requests.slice()).toEqual(["story/0?engine=gemini", "sentence/24?engine=gemini"]);
  expect(count).toBe(1);
});

test("a late Gemini status leaves current Mac audio playing", async ({ page }) => {
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/narration/*", async route => {
    await pending;
    await route.fulfill({ json: { state: "ready", starts: [0, 1] } });
  });
  const engines: string[] = [];
  await page.route("**/api/audio/**", route => {
    const name = new URL(route.request().url()).searchParams.get("engine")!;
    engines.push(name);
    return route.fulfill({ body: silentClip(40000), contentType: "audio/wav",
      headers: { "X-Engine": name } });
  });
  await page.evaluate(() => localStorage.setItem("hiyori.engine", JSON.stringify("gemini")));
  await page.reload();
  try {
    await page.getByLabel("朗讀本句", { exact: true }).click();
    await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  } finally {
    release();
  }
  await expect(page.getByRole("button", { name: /Gemini 3.8 Flash TTS/, includeHidden: true })).toBeEnabled();
  await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  await page.getByLabel("下一句", { exact: true }).click();
  await expect.poll(() => engines.slice()).toEqual(["mac", "gemini"]);
});

test("re-splitting is free and regeneration requires confirmation", async ({ page }) => {
  const queries: string[] = [];
  await page.route("**/api/narration/**", async route => {
    if (route.request().method() === "POST")
      queries.push(new URL(route.request().url()).search);
    await route.fulfill({ json: { state: "idle", saved: true, reason: "split" } });
  });
  await page.getByRole("button", { name: "朗讀設定", exact: true }).click();
  await page.getByRole("button", { name: "重新切句" }).click();
  await expect.poll(() => queries.slice()).toEqual(["?reuse_only=true"]);
  const retry = page.getByRole("button", { name: /重新生成整篇語音/ });
  page.once("dialog", dialog => dialog.dismiss());
  await retry.click();
  expect(queries).toHaveLength(1);
  page.once("dialog", dialog => dialog.accept());
  await retry.click();
  await expect.poll(() => queries.slice()).toEqual(["?reuse_only=true", "?regenerate=true"]);
});
