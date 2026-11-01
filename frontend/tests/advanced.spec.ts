import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  page.on("pageerror", (e) => {
    throw e;
  });
});
const config = (n = 2) => ({
  name: "Seat lifecycle study",
  players: Array.from({ length: n }, (_, i) => ({
    id: crypto.randomUUID(),
    name: i === 0 ? "You" : `Guest ${i}`,
    stack: 200,
  })),
  hero: 0,
  button: 0,
  hero_cards: ["As", "Kh"],
});

test("change lineup and deal next hand without reentering the table", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/hands", { data: config() });
  expect(created.ok()).toBeTruthy();
  const h = await created.json();
  expect(
    (
      await request.post(`/api/hands/${h.id}/events`, {
        data: { revision: 0, event: { type: "action", action: "fold" } },
      })
    ).ok(),
  ).toBeTruthy();
  await page.goto("/");
  await expect(page.locator(".busy")).toHaveCount(0);
  await page.locator(`.saved-hand[data-hand-id="${h.id}"]`).click();
  await page.getByRole("button", { name: "Manage seats & players" }).click();
  const dialog = page.getByRole("dialog", { name: "Manage your table" });
  await expect(dialog).toBeVisible();
  const empty = dialog.locator(".managed-seats > section").nth(2);
  await empty.getByRole("button", { name: "Add player" }).click();
  await dialog.getByLabel("Seat 3 name").fill("Sam");
  await dialog.getByLabel("Seat 3 stack").fill("50");
  await dialog.getByRole("button", { name: "Seat new player" }).click();
  await expect(empty).toContainText("Sam");
  await dialog.getByRole("button", { name: "Deal next hand" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator(".seat")).toHaveCount(3);
  await expect(page.locator(".seat").filter({ hasText: "Sam" })).toBeVisible();
  await page.screenshot({
    path: "test-results/table-lifecycle.png",
    fullPage: true,
  });
});

test("left now folds on the actual turn and keeps the pot intact", async ({
  page,
  request,
}) => {
  const c = config(3);
  const r = await request.post("/api/hands", { data: c });
  const h = await r.json();
  await page.goto("/");
  await expect(page.locator(".busy")).toHaveCount(0);
  await page.locator(`.saved-hand[data-hand-id="${h.id}"]`).click();
  await page.locator(".seat").first().click();
  const dialog = page.getByRole("dialog", { name: "Manage your table" });
  await expect(dialog).toBeVisible();
  await dialog
    .locator(".managed-seats > section")
    .first()
    .getByRole("button", { name: "Left now" })
    .click();
  await expect(
    dialog.locator(".managed-seats > section").first(),
  ).toContainText(/leav/i);
  await dialog.getByRole("button", { name: "Close table manager" }).click();
  await expect(page.locator(".seat").first()).toHaveClass(/folded/);
  const hand = await (await request.get(`/api/hands/${h.id}`)).json();
  expect(hand.revision).toBe(1);
  expect(
    hand.players.reduce((a: number, p: { stack: number }) => a + p.stack, 0) +
      hand.pot,
  ).toBe(600);
});

test("tournament lab completes a real event and exports a checkpoint", async ({
  page,
}) => {
  test.setTimeout(90000);
  await page.goto("/");
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Simulation & research" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Tournament entrants").fill("2");
  await dialog.getByLabel("Tournament prizes").fill("100, 60");
  await dialog
    .getByRole("button", { name: "Create tournament", exact: true })
    .click();
  await expect(
    dialog.getByRole("heading", { name: "Tournament in progress" }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Run to finish" }).click();
  await expect(
    dialog.getByRole("heading", { name: "Tournament complete" }),
  ).toBeVisible({ timeout: 80000 });
  await expect(dialog).toContainText("160 / 160 prize units paid");
  const download = page.waitForEvent("download");
  await dialog.getByRole("button", { name: "Export checkpoint" }).click();
  expect((await download).suggestedFilename()).toBe("poker-tournament.json");
  await page.screenshot({
    path: "test-results/tournament.png",
    fullPage: true,
  });
});

test("neural lab runs actual bounded training and reports its result", async ({
  page,
}) => {
  test.setTimeout(60000);
  await page.goto("/");
  await page.getByRole("button", { name: "Lab", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Simulation & research" });
  await dialog.getByRole("button", { name: "Solver evidence" }).click();
  await dialog.getByLabel("Neural iterations").fill("1");
  await dialog.getByLabel("Traversals per iteration").fill("10");
  await dialog.getByLabel("Training epochs").fill("20");
  await dialog.getByRole("button", { name: "Train neural model" }).click();
  await expect(dialog.getByRole("status")).toContainText(
    "Experiment complete",
    { timeout: 45000 },
  );
  await expect(dialog.getByRole("status")).toContainText(
    "No automatic promotion",
  );
  await page.screenshot({
    path: "test-results/neural-lab.png",
    fullPage: true,
  });
});
