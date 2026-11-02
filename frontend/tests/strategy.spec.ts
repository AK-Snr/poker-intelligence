import { test, expect } from "@playwright/test";

test("advanced maths shows exact draws and explicit payoff assumptions", async ({
  page,
  request,
}) => {
  const r = await request.post("/api/hands", {
    data: {
      name: "Advanced mathematics",
      players: [
        { id: "math-a", name: "A", stack: 200 },
        { id: "math-b", name: "B", stack: 200 },
      ],
      hero: 1,
      button: 0,
      hero_cards: ["As", "Ks"],
    },
  });
  let h = await r.json();
  for (const event of [
    { type: "action", action: "check_call" },
    { type: "action", action: "check_call" },
    { type: "board", cards: ["2s", "7s", "Jd"] },
  ]) {
    const e = await request.post(`/api/hands/${h.id}/events`, {
      data: { revision: h.revision, event },
    });
    expect(e.ok()).toBeTruthy();
    h = await e.json();
  }
  await page.goto("/");
  await expect(page.locator(".busy")).toHaveCount(0);
  await page.locator(`.saved-hand[data-hand-id="${h.id}"]`).click();
  await page.getByRole("button", { name: "Advanced", exact: true }).click();
  await page.getByText("Future-payoff sensitivity", { exact: true }).click();
  await page.getByLabel("Future winning payoff").fill("20");
  await page.getByLabel("Future losing cost").fill("5");
  await page.getByLabel("Equity realisation percent").fill("80");
  await page
    .getByRole("button", { name: "Analyze decision", exact: true })
    .click();
  await expect(
    page.getByText("Range, draws & payoff maths", { exact: true }),
  ).toBeVisible();
  await page.getByText("Range, draws & payoff maths", { exact: true }).click();
  await expect(
    page.getByText(/Current made-hand range advantage/),
  ).toBeVisible();
  await expect(page.getByText(/category improves by river/)).toBeVisible();
  await expect(page.getByText(/Scenario call EV:/)).toBeVisible();
  await expect(
    page.getByText(/Sensitivity arithmetic; future payments/),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/strategy-mathematics.png",
    fullPage: true,
  });
});

test("experimental all-street checkpoint returns legal probabilities without invented EV", async ({
  page,
  request,
}) => {
  const r = await request.post("/api/hands", {
    data: {
      name: "All-street checkpoint",
      players: [
        { id: "cfr-a", name: "A", stack: 12 },
        { id: "cfr-b", name: "B", stack: 12 },
      ],
      hero: 0,
      button: 0,
      hero_cards: ["As", "Ah"],
    },
  });
  const h = await r.json();
  await page.goto("/");
  await expect(page.locator(".busy")).toHaveCount(0);
  await page.locator(`.saved-hand[data-hand-id="${h.id}"]`).click();
  await page.getByRole("button", { name: "Advanced", exact: true }).click();
  await page.getByLabel("Strategy engine").selectOption("holdem_cfr");
  await page
    .getByRole("button", { name: "Analyze decision", exact: true })
    .click();
  await expect(
    page.getByText("Suggested action", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("EV not estimated by this model").first(),
  ).toBeVisible();
  await expect(
    page.getByText(/No conditional action EV or exact exploitability/),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/holdem-checkpoint.png",
    fullPage: true,
  });
});
