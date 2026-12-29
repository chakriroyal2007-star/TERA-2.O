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

test("the control room keeps unpinned cases in its queue without inventing a location or count", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-operator", email: "operator@example.com", name: "Fixture operator",
    role: "operator", organization_id: "test-org", mfa_enabled: true,
  } }));
  await page.route(/\/api\/v1\/incidents\?/, (route) => route.fulfill({ json: {
    total: 2,
    items: [
      { id: "unpinned", case_id: "FIXTURE-UNPINNED", address: "Test address", category: "medical",
        description: "Synthetic report without coordinates", status: "reported", priority: "unassessed",
        latitude: null, longitude: null, casualties_count: null, created_at: "2026-01-01T12:00:00Z" },
      { id: "pinned", case_id: "FIXTURE-PINNED", address: "Confirmed test address", category: "road_collision",
        description: "Synthetic report with no one needing assistance", status: "reported", priority: "unassessed",
        latitude: 13.123456, longitude: 79.654321, casualties_count: 0, created_at: "2026-01-01T12:00:00Z" },
    ],
  } }));
  await page.route(/\/api\/v1\/(ambulances|hospitals)(\?|$)/, (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/operations/acknowledgements", (route) => route.fulfill({ json: [] }));
  await page.goto("/app");
  await page.getByRole("button", { name: /Operator Control Room/ }).click();
  await expect(page.getByText("Incident Queue (2)", { exact: true })).toBeVisible();
  await expect(page.getByText(/No incident pin/)).toBeVisible();
  await expect(page.getByText(/Assistance count: Unknown/)).toBeVisible();
  await expect(page.getByText(/Assistance count: 0/)).toBeVisible();
  await expect(page.getByText("1 mapped on this page", { exact: true })).toBeVisible();
  await expect(page.getByText("8.4 mins", { exact: true })).toHaveCount(0);
});
