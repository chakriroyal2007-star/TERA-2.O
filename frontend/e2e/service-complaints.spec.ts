import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, user: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(`${user}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("test-passphrase-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app(?:\/.*)?$/);
}

test("citizen submits a service complaint and reads the administrator response", async ({ browser, page }) => {
  test.skip(!process.env.TERA_E2E_URL, "Requires isolated E2E fixtures");
  const message = `Synthetic complaint about locating the map instructions ${Date.now()}`;
  const reply = "We reviewed the map instructions and recorded the issue.";
  await signIn(page, "citizen");
  await page.getByRole("navigation").getByRole("link", { name: "Service complaints" }).click();
  await page.getByLabel("Describe the service issue").fill(message);
  await page.getByRole("button", { name: "Submit complaint" }).click();
  await expect(page.getByText("Complaint received.")).toBeVisible();
  await expect(page.getByText(message)).toBeVisible();

  const staff = await browser.newContext();
  try {
    const admin = await staff.newPage();
    await signIn(admin, "admin");
    await admin.getByRole("navigation").getByRole("link", { name: "Service complaints" }).click();
    const complaint = admin.locator("section.panel").filter({ has: admin.getByText(message, { exact: true }) })
      .filter({ has: admin.getByRole("button", { name: "Start review" }) }).last();
    await complaint.getByRole("button", { name: "Start review" }).click();
    await expect(admin.getByText(message, { exact: true })).toHaveCount(0);
    await admin.getByLabel("Status").selectOption("in_review");
    await expect(admin.getByText(message, { exact: true })).toBeVisible();
    const review = admin.locator("section.panel").filter({ has: admin.getByText(message, { exact: true }) }).last();
    await review.getByLabel("Response to citizen").fill(reply);
    await review.getByRole("button", { name: "Resolve complaint" }).click();
    await expect(admin.getByText(message, { exact: true })).toHaveCount(0);
    await page.reload();
    const citizenRecord = page.locator("section.panel").filter({ has: page.getByText(message, { exact: true }) }).last();
    await expect(citizenRecord.getByText(reply, { exact: true })).toBeVisible();
  } finally {
    await staff.close();
  }
});
