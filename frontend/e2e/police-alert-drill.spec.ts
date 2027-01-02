import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, role: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(role + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill("test-passphrase-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app(?:\/.*)?$/);
}

test("verified road collision sounds once at the closest drill station and returns the response", async ({ browser }) => {
  test.skip(process.env.TERA_E2E_POLICE_DRILL !== "1", "Requires synthetic police station fixtures");
  const receiver = await browser.newContext();
  const dispatcher = await browser.newContext();
  const citizen = await browser.newContext();
  try {
    const phone = await receiver.newPage();
    await phone.addInitScript(() => {
      const createOscillator = AudioContext.prototype.createOscillator;
      AudioContext.prototype.createOscillator = function () {
        const count = Number(document.documentElement.dataset.drillSignals || 0);
        document.documentElement.dataset.drillSignals = String(count + 1);
        return createOscillator.call(this);
      };
    });
    await signIn(phone, "admin");
    await phone.goto("/app/police-alert-drill");
    await phone.getByLabel("Drill station").selectOption("near");
    await phone.getByRole("button", { name: "Enable alert sound" }).click();
    await expect(phone.getByRole("button", { name: "Resume alert sound" })).toBeVisible();

    const report = await citizen.newPage();
    await report.goto("/");
    const response = await report.request.post("/api/v1/public/incidents", { data: {
      category: "road_collision",
      address: "Synthetic police drill junction",
      description: "Synthetic collision for a police drill test",
      latitude: 13.63,
      longitude: 79.41,
    } });
    expect(response.status()).toBe(201);
    const { id } = await response.json();
    await expect(phone.getByText("Waiting for a verified drill collision.")).toBeVisible();

    const operator = await dispatcher.newPage();
    await signIn(operator, "operator");
    await operator.goto(`/app/incidents/${id}`);
    await operator.getByLabel("Assessed priority").selectOption("high");
    await operator.getByLabel("Verification notes").fill("Verified synthetic collision");
    await operator.getByRole("button", { name: "Verify incident" }).click();

    await expect(phone.locator("html")).toHaveAttribute("data-drill-signals", "1");
    await phone.getByLabel("Drill station").selectOption("alternate");
    await expect(phone.getByText("Waiting for a verified drill collision.")).toBeVisible();
    await phone.getByLabel("Drill station").selectOption("near");
    await expect(phone.getByRole("button", { name: "Accept drill response" })).toBeVisible();
    await expect(phone.locator("html")).toHaveAttribute("data-drill-signals", "1");

    await operator.getByRole("button", { name: "Open police handoff" }).click();
    await expect(operator.getByText("Drill alert queued · Awaiting station acknowledgement")).toBeVisible();
    await phone.getByRole("button", { name: "Accept drill response" }).click();
    await expect(operator.getByText(/Drill accepted by/)).toBeVisible();
    await phone.getByRole("button", { name: "Mark drill unit en route" }).click();
    await expect(operator.getByText("Drill unit en route", { exact: true })).toBeVisible();
  } finally {
    await receiver.close();
    await dispatcher.close();
    await citizen.close();
  }
});
