import type { Page } from "@playwright/test";

export async function mockTranslations(page: Page) {
  const labels = Array.from({ length: 26 }, (_, i) => `測試列 ${i + 1}`);
  await page.route("**/api/articles/*", async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), translated: true, zh: labels } });
  });
  return labels;
}
