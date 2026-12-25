import { expect, test } from "@playwright/test";

test("dispatch publishes an update to private tracking and retries with the same request key", async ({ page }) => {
  const incidentId = "update-fixture";
  const caseId = "CASE-UPDATE-FIXTURE";
  const message = "Synthetic dispatch message for the reporter.";
  const createdAt = "2026-01-01T12:00:00Z";
  const update = { id: "published-update", message, created_at: createdAt };
  const attempts: Record<string, unknown>[] = [];
  let published = false;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-operator", email: "operator@example.com", role: "operator",
    name: "Fixture Operator", organization_id: "fixture-org", mfa_enabled: true,
  } }));
  await page.route("**/api/v1/incidents/" + incidentId, (route) => route.fulfill({ json: {
    id: incidentId, case_id: caseId, organization_id: "fixture-org", status: "verified",
    category: "medical", priority: "medium", address: "Synthetic site",
    description: "Synthetic incident fixture", reports: [], events: [], created_at: createdAt,
    tracking_updates: published ? [update] : [],
  } }));
  await page.route("**/api/v1/incidents/" + incidentId + "/tracking-updates", (route) => {
    attempts.push(route.request().postDataJSON());
    if (attempts.length === 1) return route.fulfill({ status: 503, json: { detail: "Simulated response loss" } });
    published = true;
    return route.fulfill({ status: 201, json: update });
  });
  await page.route("**/api/v1/public/track/TRK-UPDATE-FIXTURE", (route) => route.fulfill({ json: {
    case_id: caseId, status: "verified", timeline: [], created_at: createdAt,
    tracking_updates: published ? [update] : [],
  } }));

  await page.goto("/app/incidents/" + incidentId);
  await page.getByLabel("Dispatch message").fill(message);
  const button = page.getByRole("button", { name: "Publish to private tracking" });
  await button.click();
  await expect(page.getByText("Simulated response loss")).toBeVisible();
  await button.click();
  await expect(page.getByText("Update published.")).toBeVisible();
  await expect(page.getByText(message, { exact: true })).toBeVisible();
  expect(attempts[1]).toEqual(attempts[0]);

  await page.goto("/track/TRK-UPDATE-FIXTURE");
  await expect(page.getByRole("heading", { name: "Updates from dispatch" })).toBeVisible();
  await expect(page.getByText(message, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Publish to private tracking" })).toHaveCount(0);
});
