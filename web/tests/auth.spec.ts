import { expect, test } from "./helpers.ts";

test("setup protects the login and leads to the first server", async ({ page, open }) => {
  await open("setup");
  await expect(page).toHaveURL("/setup");
  await page.getByLabel("Choose a password").fill("a long password");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByAltText("QR code for the authenticator app")).toBeVisible();

  const code = page.getByLabel("Code from the app");
  await code.pressSequentially("000000");
  await expect(page.getByRole("alert")).toContainText("not right");
  await expect(code).toHaveValue("");
  await code.pressSequentially("123456");
  await expect(page.getByRole("link", { name: "Add your first server" })).toBeVisible();
});

test("login submits after the sixth digit and returns to the page", async ({ page, open }) => {
  await open("login", "/syncs/3");
  await expect(page).toHaveURL(/\/login\?next=%2Fsyncs%2F3/);
  await page.getByLabel("Password", { exact: true }).fill("wrong");
  const code = page.getByLabel("Code from your authenticator app");
  await expect(code).toHaveAttribute("autocomplete", "one-time-code");
  await code.pressSequentially("123456");
  await expect(page.getByRole("alert")).toContainText("not right");

  await page.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await code.pressSequentially("123456");
  await expect(page).toHaveURL("/syncs/3");
});

test("an expired session asks for the login and keeps the form", async ({ page, open }) => {
  await open("full", "/syncs/new");
  await page.getByLabel("Name").fill("My photos");
  await page.request.post("/api/auth/logout");
  await page.getByRole("button", { name: "Choose the first album" }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await page.getByLabel("Code from your authenticator app").pressSequentially("123456");
  await expect(page).toHaveURL("/syncs/new");
  await expect(page.getByLabel("Name")).toHaveValue("My photos");
});

test("settings change theme, password and authenticator", async ({ page, open }) => {
  await open("full", "/settings");
  await page.getByRole("radio", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);

  await page.getByRole("button", { name: "Change password" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Current password").fill("wrong");
  await dialog.getByLabel("New password").fill("another long password");
  await dialog.getByLabel("Code from your authenticator app").fill("123456");
  await dialog.getByRole("button", { name: "Change password" }).click();
  await expect(dialog.getByRole("alert")).toContainText("not right");
  await dialog.getByLabel("Current password").fill("correct horse battery");
  await dialog.getByLabel("Code from your authenticator app").fill("123456");
  await dialog.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("The new password is active").first()).toBeVisible();

  await page.getByRole("button", { name: "Replace" }).click();
  await dialog.getByLabel("Password", { exact: true }).fill("another long password");
  await dialog.getByLabel("Current code").fill("123456");
  await dialog.getByRole("button", { name: "Continue" }).click();
  await dialog.getByLabel("Code from the new app").fill("123456");
  await dialog.getByRole("button", { name: "Use the new app" }).click();
  await expect(dialog).toBeHidden();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/login");
});
