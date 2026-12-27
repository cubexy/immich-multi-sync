import { card, expect, test } from "./helpers.ts";

test("adding a server explains what is missing and tests the connection", async ({ page, open }) => {
  await open("empty");
  await page.getByRole("link", { name: "Add your first server" }).click();
  await page.getByLabel("Address of the server").fill("photos.example.com");
  await expect(page.getByRole("link", { name: "Create user" })).toHaveAttribute(
    "href",
    "https://photos.example.com/admin/users/new"
  );
  await expect(page.getByRole("link", { name: "Open API keys" })).toHaveAttribute(
    "href",
    "https://photos.example.com/user-settings?isOpen=api-keys"
  );

  const key = page.getByLabel("API key", { exact: true });
  const save = page.getByRole("button", { name: "Add server" });
  await key.fill("wrong");
  await expect(page.getByRole("alert")).toContainText("rejected");
  await key.fill("few");
  await expect(page.getByText("the key needs more permissions")).toBeVisible();
  await expect(save).toBeDisabled();
  await key.fill("good");
  await expect(page.getByText("Connected as Sync")).toBeVisible();
  await page.getByLabel("Name").fill("Home");
  await save.click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Home is ready" })).toBeVisible();
});

test("an account can be added only once", async ({ page, open }) => {
  await open("one", "/servers/new");
  await page.getByLabel("Address of the server").fill("https://photos.home.example");
  await page.getByLabel("API key", { exact: true }).fill("good");
  await page.getByRole("button", { name: "Add server" }).click();
  await expect(page.getByRole("alert")).toHaveText("This account is already added as Home");
});

test("a server can be renamed and asks for the key when its address changes", async ({ page, open }) => {
  await open("full", "/servers");
  await page.getByRole("link", { name: "Home" }).click();
  const address = page.getByLabel("Address of the server");
  await address.fill("https://new.example");
  await expect(page.getByText("Enter the API key again")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
  await address.fill("https://photos.home.example");
  await page.getByLabel("Name").fill("Our house");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("link", { name: "Our house" })).toBeVisible();
});

test("a server can be removed once no sync uses it", async ({ page, open }) => {
  await open("full", "/servers/1");
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(page.getByRole("dialog")).toContainText("still in use");

  await open("two", "/servers/2");
  await page.getByRole("button", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page).toHaveURL("/servers");
  await expect(page.getByRole("link", { name: "Parents" })).toHaveCount(0);
});

test("a server with a problem says why on hover, click and tap", async ({ page, open, browser }) => {
  await open("full", "/servers");
  const warning = page.getByRole("button", { name: "Mountain hut does not answer" });
  const text = page.getByText("Mountain hut does not answer");
  await warning.hover();
  await expect(text).toBeVisible();
  await page.getByRole("heading", { name: "Servers" }).hover();
  await expect(text).toBeHidden();
  await warning.click();
  await expect(text).toBeVisible();
  await expect(page).toHaveURL("/servers");

  const boxes = await page.getByRole("listitem").evaluateAll((items) => items.map((item) => item.clientHeight));
  expect(new Set(boxes).size).toBe(1);
  const middle = (box: { y: number; height: number } | null) => box!.y + box!.height / 2;
  const row = middle(await card(page, "Mountain hut").boundingBox());
  expect(Math.abs(middle(await warning.boundingBox()) - row)).toBeLessThan(1);

  const phone = await browser.newPage({ hasTouch: true, viewport: { width: 360, height: 740 } });
  await phone.goto(new URL("/api/mock/full", page.url()).href);
  await phone.goto(page.url());
  await phone.getByRole("button", { name: "Mountain hut does not answer" }).tap();
  await expect(phone.getByText("Mountain hut does not answer")).toBeVisible();
  await phone.close();
});
