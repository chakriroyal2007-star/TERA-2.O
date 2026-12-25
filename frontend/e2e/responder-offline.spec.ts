import { expect, test } from "@playwright/test";

test("queued responder progress survives reload without changing confirmed status", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, get: () => false });
  });
  let confirmed = "assigned";
  let requests = 0;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "responder-fixture", email: "responder@example.com",
    name: "Fixture responder", role: "responder", organization_id: null, mfa_enabled: true,
  }}));
  await page.route(/\/api\/v1\/missions\?/, (route) => route.fulfill({ json: [{
    id: "mission-fixture", status: confirmed, case_id: "SYNTHETIC", incident_id: "incident-fixture",
  }]}));
  await page.route("**/api/v1/missions/mission-fixture/progress", (route) => {
    const body = route.request().postDataJSON();
    expect(body.expected_status).toBe("assigned");
    expect(body.status).toBe("acknowledged");
    expect(body.client_update_id).toMatch(/^[a-f0-9-]{36}$/i);
    requests++;
    confirmed = body.status;
    return route.fulfill({ json: { status: confirmed, update_receipt: { client_update_id: body.client_update_id } } });
  });

  await page.goto("/app/missions");
  await page.getByRole("button", { name: /Confirm acknowledged/i }).click({ timeout: 10000 });
  await expect(page.getByText("acknowledged is pending.", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByText("acknowledged is pending.", { exact: false })).toBeVisible();
  expect(requests).toBe(0);
  await page.evaluate(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, get: () => true });
    window.dispatchEvent(new Event("online"));
  });
  await expect(page.getByRole("button", { name: /Confirm en route/i, exact: false })).toBeVisible();
  expect(requests).toBe(1);
});
