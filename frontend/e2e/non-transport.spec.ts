import { expect, test } from "@playwright/test";

test("responders can complete a documented non-transport mission without a transport step", async ({ page }) => {
  let completed = false;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-responder", email: "responder@example.com", name: "Fixture responder",
    role: "responder", organization_id: "fixture-org", mfa_enabled: true,
  }}));
  await page.route("**/api/v1/responder/notifications", (route) =>
    route.fulfill({ json: { items: [], unread_count: 0 } }));
  await page.route(/\/api\/v1\/missions\?/, (route) => route.fulfill({ json: [{
    id: "fixture-mission", incident_id: "fixture-incident", case_id: "SYNTHETIC",
    status: completed ? "completed" : "on_scene",
    can_complete_without_transport: !completed,
  }]}));
  await page.route("**/api/v1/missions/fixture-mission/complete-without-transport", (route) => {
    expect(route.request().method()).toBe("POST");
    completed = true;
    return route.fulfill({ json: { status: "completed" } });
  });

  await page.goto("/app/missions");
  const complete = page.getByRole("button", { name: "Complete without transport" });
  await expect(complete).toBeVisible();
  await expect(page.getByRole("button", { name: /Confirm transporting/i })).toHaveCount(0);
  await complete.click();
  await expect(complete).toHaveCount(0);
  expect(completed).toBe(true);
});
