import { expect, test } from "@playwright/test";

test("responder reads an assignment notice without accepting the mission", async ({ page }) => {
  let read = false;
  let progressRequests = 0;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "responder-fixture", email: "responder@example.com", name: "Fixture responder", role: "responder",
    organization_id: "fixture-org", mfa_enabled: true,
  }}));
  await page.route(/\/api\/v1\/missions\?/, (route) => route.fulfill({ json: [{
    id: "inbox-mission", status: "assigned", case_id: "SYNTHETIC", incident_id: "inbox-incident",
  }]}));
  await page.route("**/api/v1/responder/notifications", (route) => route.fulfill({ json: {
    unread_count: read ? 0 : 1,
    items: [{
      id: "fixture-notice", mission_id: "inbox-mission", case_id: "SYNTHETIC",
      kind: "assignment", mission_status: "assigned", created_at: "2026-10-01T12:00:00Z",
      read_at: read ? "2026-10-01T12:30:00Z" : null,
    }],
  }}));
  await page.route("**/api/v1/responder/notifications/fixture-notice/read", (route) => {
    read = true;
    return route.fulfill({ json: { id: "fixture-notice", read_at: "2026-10-01T12:30:00Z" } });
  });
  await page.route("**/api/v1/missions/inbox-mission/progress", (route) => {
    progressRequests++;
    return route.fulfill({ json: {} });
  });
  await page.goto("/app/missions");
  await expect(page.getByText("Mission assigned · SYNTHETIC")).toBeVisible();
  await expect(page.getByText("1 unread", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Mark as read" }).click();
  await expect(page.getByText("0 unread", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Confirm acknowledged/i })).toBeVisible();
  expect(progressRequests).toBe(0);
});
