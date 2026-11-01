import { test, expect } from "@playwright/test";
const browserErrors: string[] = [];
test.beforeEach(async ({ page }) => {
  browserErrors.length = 0;
  page.on("pageerror", (e) => browserErrors.push(e.message));
});
test.afterEach(() => {
  expect(browserErrors).toEqual([]);
});
test("local study workflow: create, cards, analysis, replay, fork and export", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Set up a hand" }).first().click();
  await page.getByLabel("Hand name").fill("Browser study");
  await page.getByLabel("Players", { exact: true }).selectOption("2");
  await page.getByLabel("Seat 1 dealer").check();
  await page.getByRole("button", { name: "Create hand", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Browser study", exact: true }),
  ).toBeVisible();
  await page.locator(".your-cards button").first().click();
  await page.getByRole("button", { name: "Select As", exact: true }).click();
  await page.getByRole("button", { name: "Select Kh", exact: true }).click();
  await page.getByRole("button", { name: "Use 2 cards" }).click();
  await expect(
    page.getByRole("button", { name: "Analyze decision", exact: true }),
  ).toBeEnabled();
  await page
    .getByRole("button", { name: "Analyze decision", exact: true })
    .click();
  await expect(page.getByText("Estimated equity", { exact: true })).toBeVisible(
    { timeout: 60000 },
  );
  await page.screenshot({
    path: "test-results/analysis-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Advanced", exact: true }).click();
  await page.getByRole("button", { name: /Opponent ranges/ }).click();
  await page
    .getByRole("button", { name: "AKs weight 0%", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "AKs weight 100%", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Use range" }).click();
  await page.getByRole("button", { name: "Call 1", exact: true }).click();
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await page.getByRole("button", { name: /Deal flop/ }).click();
  for (const c of ["2s", "3h", "4d"])
    await page
      .getByRole("button", { name: `Select ${c}`, exact: true })
      .click();
  await page.getByRole("button", { name: "Use 3 cards" }).click();
  await expect(page.locator(".board")).toContainText("2");
  await page.getByRole("button", { name: "Previous event" }).click();
  await expect(
    page.getByRole("button", { name: "Live", exact: true }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Fork", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      name: "Browser study · variation",
      exact: true,
    }),
  ).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export", exact: true }).click();
  expect((await downloadPromise).suggestedFilename()).toBe(
    "Browser study · variation.json",
  );
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.screenshot({ path: "test-results/desktop.png", fullPage: true });
});
test("mobile layout and keyboard dismiss", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Set up a hand" }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({ path: "test-results/mobile.png", fullPage: true });
});

test("showdown card entry settles the hand; import and undo remain usable", async ({
  page,
  request,
}) => {
  const handName = `Showdown browser test ${Date.now()}`;
  const res = await request.post("http://127.0.0.1:8001/api/hands", {
    data: {
      name: handName,
      players: [
        { id: "p0", name: "You", stack: 20 },
        { id: "p1", name: "Alex", stack: 20 },
      ],
      button: 0,
      hero: 0,
      small_blind: 1,
      big_blind: 2,
      ante: 0,
      rake: 0,
      hero_cards: ["As", "Ah"],
    },
  });
  let h = await res.json();
  for (const event of [
    { type: "action", action: "raise", amount: 20 },
    { type: "action", action: "check_call" },
  ]) {
    const r = await request.post(
      `http://127.0.0.1:8001/api/hands/${h.id}/events`,
      { data: { revision: h.revision, event } },
    );
    expect(r.ok(), await r.text()).toBeTruthy();
    h = await r.json();
  }
  await page.goto("/");
  await page
    .getByRole("button", { name: new RegExp(handName + " Revision") })
    .click();
  await page.getByRole("button", { name: "Add Alex’s cards" }).click();
  await page.getByRole("button", { name: "Select Ks", exact: true }).click();
  await page.getByRole("button", { name: "Select Kh", exact: true }).click();
  await page.getByRole("button", { name: "Use 2 cards" }).click();
  for (const cards of [["2s", "3h", "4d"], ["8c"], ["9d"]]) {
    await page.getByRole("button", { name: /Deal (flop|turn|river)/ }).click();
    for (const c of cards)
      await page
        .getByRole("button", { name: `Select ${c}`, exact: true })
        .click();
    await page
      .getByRole("button", { name: `Use ${cards.length} cards` })
      .click();
  }
  await expect(page.getByText("Hand settled", { exact: true })).toBeVisible();
  await expect(
    page.getByText("You +20 chips net", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Record opponent profiles", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Profiles recorded", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Advanced", exact: true }).click();
  await page.getByRole("button", { name: /Opponent ranges/ }).click();
  await expect(
    page.getByRole("heading", { name: "Observed tendencies" }),
  ).toBeVisible();
  await expect(page.getByRole("table")).toContainText("VPIP");
  await page.getByRole("button", { name: "Close range editor" }).click();
  await page
    .getByRole("button", { name: "Undo last event", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: /Deal (turn|river)/ }),
  ).toBeVisible();
  const data = await (
    await request.get(`http://127.0.0.1:8001/api/hands/${h.id}/export`)
  ).json();
  await page.locator("input[type=file]").setInputFiles({
    name: "test-hand.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
  await expect(
    page.getByRole("heading", { name: handName, exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("six-seat mobile table fits without overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Set up a hand" }).first().click();
  await page.getByRole("button", { name: "Create hand", exact: true }).click();
  await expect(page.locator(".seat")).toHaveCount(6);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "test-results/mobile-six-seats.png",
    fullPage: true,
  });
});

test("advanced setup persists integer antes, rake and stable IDs", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Advanced", exact: true }).click();
  await page.getByRole("button", { name: "Set up a hand" }).first().click();
  await page.getByLabel("Ante", { exact: true }).fill("1");
  await page.getByLabel("Rake (%)", { exact: true }).fill("5");
  await page.getByLabel("Rake cap", { exact: true }).fill("4");
  await page
    .getByText("Stable player identities (optional)", { exact: true })
    .click();
  await page
    .getByLabel("Seat 2 identity", { exact: true })
    .fill("stable-alex-test");
  const created = page.waitForResponse(
    (r) => r.url().endsWith("/api/hands") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Create hand", exact: true }).click();
  const h = await (await created).json();
  expect(h.config.ante).toBe(1);
  expect(h.config.rake).toBe(0.05);
  expect(h.config.rake_cap).toBe(4);
  expect(h.players[1].id).toBe("stable-alex-test");
  expect(h.players[0].id).not.toBe("p0");
  await expect(page.getByRole("alert")).toHaveCount(0);
});
