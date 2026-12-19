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

test("Mac voice generates and reuses audio for sentence playback", async ({
  page,
}) => {
  await page.getByRole("button", { name: "朗讀設定", exact: true }).click();
  await page.getByText("僅用 Mac 內建語音").click();
  await page.getByLabel("關閉設定").click();
  for (const name of [
    "朗讀本句",
    "重播本句",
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
    if (name === "重播本句" || name === "上一句")
      expect(r.headers()["x-cached"]).toBe("1");
    await expect(page.getByLabel("暫停", { exact: true })).toBeVisible();
    if (name === "朗讀本句") {
      await page.getByLabel("暫停", { exact: true }).click();
      await page.getByLabel("繼續朗讀").click();
    }
  }
  await expect(page.locator(".position span")).toHaveText("1 / 26 句");
});

test("full reading plays each sentence once in order and stops", async ({
  page,
}) => {
  const nums: number[] = [];
  const wav = Buffer.alloc(44 + 1600);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(8000, 24);
  wav.writeUInt32LE(16000, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(wav.length - 44, 40);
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
  const labels = Array.from({ length: 26 }, (_, i) => `測試列 ${i + 1}`);
  await page.route("**/api/articles/*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), zh: labels } });
  });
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
