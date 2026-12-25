import { expect, test } from "@playwright/test";

test("the dispatch queue shows a delayed GPS fix and clears it when updates resume", async ({ page }) => {
  let delayed = true;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-operator", email: "operator@example.com", name: "Fixture operator",
    role: "operator", organization_id: "test-org", mfa_enabled: true,
  } }));
  await page.route(/\/api\/v1\/incidents\?/, (route) => route.fulfill({ json: { items: [], total: 0 } }));
  await page.route("**/api/v1/operations/acknowledgements", (route) => route.fulfill({ json: delayed ? [{
    incident_id: "incident-fixture", case_id: "CASE-GPS-FIXTURE", mission_id: "mission-fixture",
    kind: "gps_delayed", recipient: "AMB-FIXTURE", waiting_since: "2026-01-01T12:00:00Z",
  }] : [] }));

  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Dispatch follow-up" })).toBeVisible();
  await expect(page.getByText(/Ambulance GPS delayed/)).toBeVisible();
  await expect(page.getByRole("link", { name: "CASE-GPS-FIXTURE" })).toHaveAttribute("href", "/app/incidents/incident-fixture");
  await expect(page.getByText(/Last GPS update/)).toBeVisible();
  delayed = false;
  await expect(page.getByText(/Ambulance GPS delayed/)).toHaveCount(0, { timeout: 15000 });
});
