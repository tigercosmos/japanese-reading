import { expect, test } from "@playwright/test";
import { mockTranslations } from "./article";
import { silentClip } from "./clip";

test.use({ baseURL: "http://127.0.0.1:8777", viewport: { width: 375, height: 812 } });
const ready = { state: "ready", starts: Array.from({ length: 26 }, (_, i) => i) };

for (const mode of ["全文朗讀", "單句循環"]) {
  test(`${mode} survives failed manual and successful automatic reconnects`, async ({ page, context }) => {
    await page.route("**/api/narration/*", route => route.fulfill({ json: ready }));
    let requests = 0;
    await page.route("**/api/audio/**", route => {
      requests++;
      return route.fulfill({
        headers: { "X-Engine": "gemini", "X-Cached": "1" },
        contentType: "audio/wav", body: silentClip(80000),
      });
    });
    await page.goto("/");
    await page.getByRole("button", { name: "下載文章與錄音" }).click();
    await expect(page.getByRole("status")).toContainText("文章與錄音已下載");
    if (mode === "單句循環") {
      await page.locator("nav").getByText("文章庫").click();
      await page.locator(".tile b").nth(1).click();
      await expect(page.locator("h1")).not.toHaveText("まねきねこ");
    }
    await context.setOffline(true);
    await page.reload();
    await expect(page.locator("h1")).toHaveText("まねきねこ");
    await page.evaluate(() => {
      const play = HTMLMediaElement.prototype.play;
      HTMLMediaElement.prototype.play = function () {
        document.body.dataset.plays = String(Number(document.body.dataset.plays || 0) + 1);
        return play.call(this);
      };
    });
    await page.getByRole("button", { name: mode }).click();
    const pause = page.getByLabel("暫停", { exact: true });
    await expect(pause).toBeVisible();
    const failed = page.waitForEvent("requestfailed", req => req.url().endsWith("/api/articles"));
    await page.getByRole("button", { name: "重新連線" }).click();
    await failed;
    await expect(page.getByRole("button", { name: "重新連線" })).toBeVisible();
    await expect(pause).toBeVisible();
    await page.route("**/api/articles/*", async route => {
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...await response.json(), title: "新版" } });
    });
    const refreshed = page.waitForResponse(r => r.url().includes("/api/articles/"));
    await context.setOffline(false);
    await refreshed;
    await expect(page.locator(".offline-status")).toHaveCount(0);
    await expect(page.locator("h1")).toHaveText("まねきねこ");
    await expect(pause).toBeVisible();
    await expect(page.locator("body")).toHaveAttribute("data-plays", "1");
    expect(requests).toBe(27);
    await page.getByRole("button", { name: mode === "全文朗讀" ? "停止全文" : "單句循環" }).click();
    await expect(page.locator("h1")).toHaveText("新版");
  });
}

test("reopen a downloaded story offline, play both modes and delete it", async ({ page, context }) => {
  await mockTranslations(page);
  const requests: string[] = [];
  await context.route("**/api/narration/*", route => route.fulfill({ json: ready }));
  await context.route("**/api/audio/**", route => {
    requests.push(route.request().url());
    return route.fulfill({
      headers: { "X-Engine": "gemini", "X-Cached": "1" },
      contentType: "audio/wav", body: silentClip(16000),
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "下載文章與錄音" }).click();
  await expect(page.getByRole("status")).toContainText("文章與錄音已下載");
  expect(requests).toHaveLength(27);
  expect(requests.every(url => url.endsWith("?engine=gemini"))).toBe(true);
  expect(requests[0]).toContain("/story/0?");
  await page.getByRole("button", { name: "朗讀本句" }).click();
  await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  expect(requests).toHaveLength(27);
  await page.locator("nav").getByText("文章庫").click();
  await page.getByRole("button", { name: "已下載" }).click();
  await expect(page.locator(".tile")).toHaveCount(1);
  await page.close();

  await context.setOffline(true);
  const app = await context.newPage();
  await app.goto("/");
  await expect(app.locator(".offline-status")).toContainText("離線閱讀 · 1 篇");
  await expect(app.locator("h1")).toHaveText("まねきねこ");
  expect(await app.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  await app.locator(".translate").click();
  await expect(app.locator(".translate")).toHaveAttribute("aria-pressed", "true");
  await app.getByRole("button", { name: "單句循環" }).click();
  await expect(app.getByLabel("暫停", { exact: true })).toBeVisible();
  await app.getByRole("button", { name: "下一句" }).click();
  await expect(app.locator(".position span")).toHaveText("2 / 26 句");
  await app.getByRole("button", { name: "全文朗讀" }).click();
  await expect(app.getByLabel("暫停", { exact: true })).toBeVisible();
  await expect(app.getByRole("button", { name: "停止全文" })).toBeVisible();
  expect(requests).toHaveLength(27);
  app.once("dialog", dialog => dialog.accept());
  await app.getByRole("button", { name: "移除離線下載" }).click();
  await expect(app.locator(".empty")).toContainText("沒有下載文章");
  await app.reload();
  await expect(app.locator(".empty")).toContainText("沒有下載文章");
  expect(await app.evaluate(async () => {
    const db = indexedDB.open("hiyori-offline");
    return new Promise<number>(resolve => {
      db.onsuccess = () => {
        const count = db.result.transaction("audio").objectStore("audio").count();
        count.onsuccess = () => resolve(count.result);
      };
    });
  })).toBe(0);
});

test("failed audio upgrade preserves text when the Mac becomes unreachable", async ({ page }) => {
  let prepared = false;
  await page.route("**/api/narration/*", route =>
    route.fulfill({ json: prepared ? ready : { state: "idle" } }));
  await page.goto("/");
  await page.getByRole("button", { name: "下載文章", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("文章已下載");
  prepared = true;
  await page.route("**/api/audio/**", route => route.fulfill({ status: 409 }));
  await page.reload();
  await page.getByRole("button", { name: "下載文章與錄音" }).click();
  await expect(page.getByRole("status")).toContainText("無法更新");
  await page.route("**/api/**", route => route.abort());
  await page.reload();
  await expect(page.locator(".offline-status")).toContainText("離線閱讀 · 1 篇");
  await expect(page.getByRole("status")).toContainText("文章已下載");
  await page.getByRole("button", { name: "朗讀本句" }).click();
  await expect(page.getByRole("alert")).toContainText("尚未存在此裝置");
});

test("saved article reuses the Mac fallback for Chirp offline", async ({ context, page }) => {
  await page.route("**/api/narration/*", route => route.fulfill({ json: { state: "idle" } }));
  let sent = 0;
  await page.route("**/api/audio/**", route => {
    sent++;
    return route.fulfill({
      headers: { "X-Engine": "mac", "X-Fallback": "limit" },
      body: silentClip(16000), contentType: "audio/wav",
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "下載文章", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("文章已下載");
  await page.getByRole("button", { name: "朗讀本句" }).click();
  await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  await context.setOffline(true);
  await page.reload();
  await page.getByRole("button", { name: "朗讀本句" }).click();
  await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
  expect(sent).toBe(1);
});
