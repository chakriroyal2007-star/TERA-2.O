import { expect, test } from "@playwright/test";

test("an operator explicitly checks in, renews duty, and checks out", async ({ page }) => {
  await page.clock.install();
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "desk-operator", name: "Desk Fixture", email: "operator@example.test",
    role: "operator", organization_id: "fixture-org", mfa_enabled: true,
  } }));
  let active = false;
  const actions: string[] = [];
  await page.route("**/api/v1/operations/desk-duty", (route) => {
    if (route.request().method() === "POST") {
      const { action } = route.request().postDataJSON();
      actions.push(action);
      if (action === "start") active = true;
      if (action === "stop") active = false;
    }
    return route.fulfill({ json: { active, expires_at: active ? "2026-12-31T12:00:00Z" : null } });
  });
  await page.goto("/app");
  await expect(page.getByText("Off dispatch duty", { exact: true })).toBeVisible();
  expect(actions).toEqual([]);
  await page.getByRole("button", { name: "Start dispatch duty" }).click();
  await expect(page.getByText("Checked in for dispatch", { exact: true })).toBeVisible();
  await page.clock.fastForward(31000);
  await expect.poll(() => actions).toEqual(["start", "heartbeat"]);
  await page.getByRole("button", { name: "End dispatch duty" }).click();
  await expect(page.getByText("Off dispatch duty", { exact: true })).toBeVisible();
  expect(actions).toEqual(["start", "heartbeat", "stop"]);
});
