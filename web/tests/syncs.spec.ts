import { card, choose, expect, test } from "./helpers.ts";

test("create a sync by picking albums", async ({ page, open }) => {
  await open("two");
  await page.getByRole("link", { name: "Create the first sync" }).click();
  await page.getByRole("button", { name: "Start sync" }).click();
  await expect(page.getByRole("alert")).toHaveText("Choose at least two albums");

  await choose(page, "Home", /Hochzeit/);
  await expect(page.getByText("Sync is only a Viewer of this album")).toBeVisible();
  await choose(page, "Parents", /Enkelkinder/);
  await expect(page.getByLabel("Name")).toHaveValue("Hochzeit Anna & Jörg and Enkelkinder");
  await expect(page.getByText("943 photos go to Parents")).toBeVisible();

  await page.getByRole("combobox", { name: /Enkelkinder/ }).click();
  await page.getByRole("option", { name: /Only sends/ }).click();
  await expect(page.getByRole("alert")).toContainText("No album receives photos");
  await page.getByRole("combobox", { name: /Enkelkinder/ }).click();
  await page.getByRole("option", { name: /Only receives/ }).click();

  await page.getByRole("radio", { name: "Custom" }).click();
  await page.getByLabel("Amount").fill("2");
  await page.getByRole("radio", { name: "Hours", exact: true }).click();
  await page.getByRole("switch", { name: "Sync removals" }).click();
  await page.getByLabel("Name").fill("Wedding");
  await page.getByRole("button", { name: "Start sync" }).click();

  await expect(page.getByRole("heading", { name: "Wedding" })).toBeVisible();
  await expect(page.getByRole("progressbar")).toBeVisible();
  await expect(page.getByText("Up to date, checked just now", { exact: true })).toBeVisible({ timeout: 15000 });
  await expect(page.getByText("Checks every 2 hours")).toBeVisible();
  await expect(page.getByText("312 photos copied")).toBeVisible();
});

test("pasted links choose the album, explain public links and offer unknown servers", async ({ page, open }) => {
  await open("two", "/syncs/new");
  await page.getByRole("button", { name: "Choose the first album" }).click();
  const search = page.getByRole("searchbox");
  await search.fill("https://photos.home.example/share/abc");
  await expect(page.getByText("This is a public link")).toBeVisible();
  await search.fill("https://photos.home.example/albums/00000102-1f2e-4c3b-9a8d-7e6f5a4b3c2d");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.getByText("Home, 12,480 photos")).toBeVisible();

  await page.getByRole("button", { name: "Choose the second album" }).click();
  await search.fill("https://anna.example/albums/00000301-1f2e-4c3b-9a8d-7e6f5a4b3c2d");
  await page.getByRole("button", { name: "Add this server" }).click();
  await expect(page.getByLabel("Address of the server")).toHaveValue("https://anna.example");
  await page.getByLabel("API key", { exact: true }).fill("good");
  await page.getByLabel("Name").fill("Anna");
  await page.getByRole("button", { name: "Add server" }).click();

  await expect(page).toHaveURL("/syncs/new");
  await expect(page.getByText("Home, 12,480 photos")).toBeVisible();
  await expect(page.getByText("Anna, 12,412 photos")).toBeVisible();
  await expect(page.getByLabel("Name")).toHaveValue("Familie");
});

test("the picker works with the keyboard", async ({ page, open }) => {
  await open("two", "/syncs/new");
  await page.getByRole("button", { name: "Choose the first album" }).press("Enter");
  await expect(page.getByRole("searchbox")).toBeFocused();
  await expect(page.getByRole("button", { name: /^Garden/ })).toBeVisible();
  for (const key of ["ArrowDown", "ArrowRight", "ArrowDown", "Enter"]) await page.keyboard.press(key);
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.getByText("Home, 943 photos")).toBeVisible();
});

test("pause, resume, run and stop react at once", async ({ page, open }) => {
  await open("full");
  const sync = card(page, "Sommer in Südtirol");
  await sync.getByRole("button", { name: "Pause" }).click();
  await expect(sync.getByText("Paused")).toBeVisible();
  await sync.getByRole("button", { name: "Resume" }).click();
  await expect(sync.getByText(/Copying \d+ of 24 photos/)).toBeVisible();
  await sync.getByRole("button", { name: "Stop" }).click();
  await expect(sync.getByText(/Stopped, continues in/)).toBeVisible();
  await sync.getByRole("button", { name: "Sync now" }).click();
  await expect(sync.getByText("Up to date, checked just now", { exact: true })).toBeVisible({ timeout: 10000 });
});

test("a problem shows its details", async ({ page, open }) => {
  await open("full");
  await expect(card(page, "Hiking")).toContainText("Mountain hut does not answer");
  await page.getByRole("link", { name: /^Weihnachten/ }).click();
  await page.getByRole("button", { name: /3 photos could not be synced/ }).click();
  await expect(page.getByText("IMG_2031.HEIC on Parents")).toBeVisible();
  await expect(page.getByText("This photo is in the trash of Sync")).toBeVisible();
});

test("editing guards unsaved changes and saves", async ({ page, open }) => {
  await open("full");
  await page.getByRole("link", { name: "Kreta" }).click();
  await page.getByRole("link", { name: "Edit" }).click();
  await page.getByLabel("Name").fill("Crete");
  await page.getByRole("button", { name: "Back" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Keep editing" }).click();
  await page.getByRole("button", { name: "Remove Kreta on Parents" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { name: "Crete" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Parents/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Back" }).click();
  await expect(page).toHaveURL("/");
});

test("deleting asks first and says that photos stay", async ({ page, open }) => {
  await open("full", "/syncs/1");
  await page.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("dialog")).toContainText("All photos stay where they are");
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page).toHaveURL("/");
  await expect(card(page, "Familie")).toBeVisible();
  await expect(card(page, "Sommer in Südtirol")).toHaveCount(0);
});

test("a run that ends at once does not look busy", async ({ page, open }) => {
  await open("full", "/syncs/1");
  await page.route("**/api/syncs/1/run", (route) => route.fulfill({ status: 202 }));
  const started = page.waitForResponse("**/api/syncs/1/run");
  await page.getByRole("button", { name: "Sync now" }).click();
  await started;
  await expect(page.getByRole("button", { name: "Sync now" })).toBeVisible();
  await expect(page.getByText("Comparing the albums")).toBeHidden();
});

test("removals are synced until a chosen day", async ({ page, open }) => {
  await open("full", "/syncs/1/edit");
  const body = () => page.waitForRequest((request) => request.method() === "PATCH").then((r) => r.postDataJSON());
  const save = page.getByRole("button", { name: "Save" });
  const removals = page.getByRole("switch", { name: "Sync removals" });
  const day = page.getByLabel("Last day");
  const until = page.getByText("Removals are synced until");

  await expect(page.getByRole("radio", { name: "1 week" })).toBeHidden();
  await removals.click();
  await expect(page.getByRole("radio", { name: "1 week" })).toBeChecked();
  await page.getByRole("radio", { name: "Date" }).click();
  await day.fill("2020-01-31");
  await save.click();
  await expect(page.getByRole("alert")).toHaveText("Choose today or a later day");
  await day.fill("2090-01-31");
  let sent = body();
  await save.click();
  expect(new Date((await sent).mirror_until)).toEqual(new Date("2090-01-31T23:59:59"));
  await expect(until).toHaveText("Removals are synced until 31 January 2090");

  await page.getByRole("link", { name: "Edit" }).click();
  await expect(day).toHaveValue("2090-01-31");
  await page.getByRole("radio", { name: "Never" }).click();
  sent = body();
  await save.click();
  expect(await sent).toMatchObject({ mirror_removals: true, mirror_until: null });
  await expect(page.getByText("Checks every")).toBeVisible();
  await expect(until).toBeHidden();
});

test("the bee flies only while a sync runs and finishes its lap", async ({ page, open }) => {
  const place = () =>
    page
      .getByRole("link", { name: "Immich Multi Sync" })
      .locator("svg mask g[transform]")
      .first()
      .getAttribute("transform");
  await page.clock.install();
  await open("two");
  await expect(page.getByRole("link", { name: "Create the first sync" })).toBeVisible();
  const rest = await place();
  await page.clock.runFor(1000);
  expect(await place()).toBe(rest);

  await open("full");
  await expect(page.getByRole("progressbar").first()).toBeVisible();
  await page.clock.runFor(4000);
  expect(await place()).not.toBe(rest);
  await card(page, "Familie").getByRole("button", { name: "Pause" }).click();
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await page.clock.runFor(2000);
  expect(await place()).not.toBe(rest);
  await page.clock.runFor(8000);
  expect(await place()).toBe(rest);
});

test("all cards of the overview have the same layout", async ({ page, open }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await open("full");
  await expect(page.getByRole("progressbar").first()).toBeVisible();
  const layouts = await page
    .getByRole("main")
    .locator("ul > li:has(h2)")
    .evaluateAll((cards) =>
      cards.map((card) => {
        const { top, left, right, height } = card.getBoundingClientRect();
        const albums = [...card.querySelectorAll(":scope ul li")].map((album) => album.getBoundingClientRect());
        const name = card.querySelector(":scope ul p")!.getBoundingClientRect();
        const first = albums[0];
        const last = albums.at(-1)!;
        return [height, first.top - top, last.top - top, name.top - top, first.left - left, right - last.right]
          .map(Math.round)
          .join();
      })
    );
  expect(layouts.length).toBeGreaterThan(4);
  expect(new Set(layouts).size).toBe(1);
});

test("the bee is off until it is turned on in the settings", async ({ page, open }) => {
  const bees = page.locator("main svg[viewBox^='-']");
  await open("full");
  await expect(page.getByRole("progressbar").first()).toBeVisible();
  await expect(bees).toHaveCount(0);

  await page.goto("/settings");
  const setting = page.getByRole("switch", { name: "Bee" });
  await expect(setting).not.toBeChecked();
  await setting.click();
  await page.reload();
  await expect(setting).toBeChecked();
  await page.goto("/");
  await expect(bees).not.toHaveCount(0);
});

test.describe("with the bee", () => {
  test.beforeEach(({ page }) => page.addInitScript(() => localStorage.setItem("bee", "on")));

  test("the bee shows how a sync is doing", async ({ page, open }) => {
    await open("full");
    const bee = (name: string, kind: string) => card(page, name).locator(`svg .animate-${kind}`);
    await expect(bee("Familie", "hover")).toHaveCount(1);
    await expect(bee("Hiking", "shiver")).toHaveCount(1);
    await expect(bee("Hochzeit Anna & Jörg", "doze")).toHaveCount(3);
    await expect(card(page, "Sommer in Südtirol").locator("svg[viewBox^='-']")).toHaveCount(0);

    await card(page, "Familie").getByRole("button", { name: "Pause" }).click();
    await expect(bee("Familie", "doze")).toHaveCount(3);
    await expect(bee("Familie", "hover")).toHaveCount(0);
  });

  test("the bee stays visible without motion", async ({ page, open }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await open("full", "/syncs/5");
    const letters = page.locator("svg .animate-doze");
    await expect(letters).toHaveCount(3);
    await page.waitForTimeout(200);
    for (const letter of await letters.all()) await expect(letter).toHaveCSS("opacity", "1");
  });

  test("the bee flies from the start button to the progress bar", async ({ page, open }) => {
    await open("two", "/syncs/new");
    await choose(page, "Home", /Hochzeit/);
    await choose(page, "Parents", /Enkelkinder/);
    await page.getByRole("button", { name: "Start sync" }).click();
    await page.waitForFunction(() => document.documentElement.matches(":active-view-transition"));
    await expect(page.getByRole("progressbar")).toBeVisible();
    await expect(page.locator("main svg .animate-hover")).toHaveCount(1);
  });
});
