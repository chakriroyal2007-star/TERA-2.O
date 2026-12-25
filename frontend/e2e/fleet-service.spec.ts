import { expect, test } from "@playwright/test";

test("administrator records a vehicle inspection and returns it to service", async ({ page }) => {
  test.skip(!process.env.TERA_E2E_URL, "Requires isolated E2E fixtures");
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("test-passphrase-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: "Resources", exact: true }).click();
  const registration = `SERVICE-${Date.now()}`;
  const fleet = page.locator("section.panel").filter({
    has: page.getByRole("heading", { name: "Ambulance registry", exact: true }),
  });
  await fleet.locator('select[name="organization_id"]').selectOption({ label: "E2E control" });
  await fleet.getByLabel(/Registration number/).fill(registration);
  await fleet.getByRole("button", { name: "Register ambulance" }).click();
  const row = fleet.getByRole("row").filter({ hasText: registration });
  await expect(row.getByText("available", { exact: true })).toBeVisible();

  await row.getByText("Remove from service", { exact: true }).click();
  await row.getByLabel("Service change reason").fill("Synthetic scheduled safety inspection");
  await row.getByRole("button", { name: "Confirm service status" }).click();
  await expect(row.getByText("unavailable", { exact: true })).toBeVisible();
  await row.getByText("Return to service", { exact: true }).click();
  await row.getByLabel("Service change reason").fill("Synthetic safety inspection completed");
  await row.getByRole("button", { name: "Confirm service status" }).click();
  await expect(row.getByText("available", { exact: true })).toBeVisible();
  await page.reload();
  await expect(row.getByText("available", { exact: true })).toBeVisible();
});
