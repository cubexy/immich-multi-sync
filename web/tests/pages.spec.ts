import { expect, test } from "./helpers.ts";

const pages = [
  ["/", "Syncs"],
  ["/syncs/1", "Sommer in Südtirol"],
  ["/syncs/2", "Familie"],
  ["/syncs/3", /^Weihnachten/],
  ["/syncs/new", "New sync"],
  ["/syncs/5/edit", "Edit sync"],
  ["/servers", "Servers"],
  ["/servers/new", "Add server"],
  ["/servers/2", "Parents"],
  ["/settings", "Settings"],
  ["/syncs", "This page does not exist"],
  ["/no/such/page", "This page does not exist"]
] as const;

test.describe("on a phone", () => {
  test.use({ viewport: { width: 360, height: 740 }, hasTouch: true, isMobile: true });

  // open() also fails on console errors
  for (const [path, title] of pages)
    test(`${path} opens directly without errors or sideways scrolling`, async ({ page, open }) => {
      await open("full", path);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(page.locator("[aria-busy]")).toHaveCount(0);
      const hidden = await page.evaluate(() => {
        const { scrollWidth, clientWidth } = document.documentElement;
        return scrollWidth - clientWidth;
      });
      expect(hidden).toBe(0);
    });

  test("navigation and actions are one tap away", async ({ page, open }) => {
    await open("full");
    const navigation = page.getByRole("navigation", { name: "Main" });
    for (const name of ["Servers", "Settings", "Syncs"]) {
      await navigation.getByRole("link", { name }).tap();
      await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    }
    await page.getByRole("link", { name: "Familie" }).tap();
    await page.getByRole("button", { name: "More" }).tap();
    await page.getByRole("menuitem", { name: "Edit" }).tap();
    await expect(page).toHaveURL("/syncs/2/edit");
    await page.getByRole("button", { name: "Back" }).tap();
    await expect(page).toHaveURL("/syncs/2");
  });

  test("the settings show the version", async ({ page, open }) => {
    await open("full", "/settings");
    await expect(page.getByRole("link", { name: "on GitHub" })).toHaveText(/^\d+\.\d+\.\d+$/);
  });
});

test("the sidebar shows the version", async ({ page, open }) => {
  await open("full");
  await expect(page.getByRole("link", { name: "on GitHub" })).toHaveText(/^\d+\.\d+\.\d+$/);
});

for (const [scenario, path] of [
  ["login", "/login"],
  ["login", "/unknown"],
  ["setup", "/setup"]
] as const)
  test(`${path} opens directly without errors before the login`, async ({ page, open }) => {
    await open(scenario, path);
    await expect(page.getByLabel(/password/i).first()).toBeVisible();
  });
