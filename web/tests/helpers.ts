import { test as base, expect, type Page } from "@playwright/test";

type Scenario = "setup" | "login" | "empty" | "one" | "two" | "full";

export const test = base.extend<{ open: (scenario: Scenario, path?: string) => Promise<void> }>({
  open: async ({ page }, use) => {
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error" && !message.text().startsWith("Failed to load resource"))
        problems.push(message.text());
    });
    await use(async (scenario, path) => {
      await page.goto(`/api/mock/${scenario}`);
      if (path) await page.goto(path);
    });
    expect(problems).toEqual([]);
  }
});

export const choose = async (page: Page, server: string, album: string | RegExp) => {
  await page
    .getByRole("button", { name: /^Choose the|^Add another album/ })
    .first()
    .click();
  await page.getByRole("dialog").getByRole("region", { name: server }).getByRole("button", { name: album }).click();
};

export const card = (page: Page, name: string) =>
  page.getByRole("listitem").filter({ has: page.getByRole("heading", { name, exact: true }) });

export { expect };
