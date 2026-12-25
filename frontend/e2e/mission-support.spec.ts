import { expect, test } from "@playwright/test";

test("dispatch acknowledges and resolves a responder request", async ({ page }) => {
  let state = "pending";
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-operator", email: "operator@example.com", name: "Fixture operator",
    role: "operator", organization_id: "test-org", mfa_enabled: true,
  }}));
  await page.route(/\/api\/v1\/missions\?/, (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/dispatch/mission-support", (route) => route.fulfill({ json:
    state === "resolved" ? [] : [{
      id: "support-fixture", mission_id: "mission-fixture", case_id: "SYNTHETIC",
      kind: "backup", status: state, details: "Synthetic backup request",
    }],
  }));
  await page.route("**/api/v1/missions/mission-fixture/support/support-fixture/review", (route) => {
    const payload = route.request().postDataJSON();
    if (state === "pending") expect(payload).toEqual({ status: "acknowledged" });
    else expect(payload).toEqual({ status: "resolved", resolution: "Synthetic resolution" });
    state = payload.status;
    return route.fulfill({ json: { status: state } });
  });
  await page.goto("/app/missions");
  await page.getByRole("button", { name: "Acknowledge", exact: true }).click();
  await page.getByLabel("Resolution for the responder").fill("Synthetic resolution");
  await page.getByRole("button", { name: "Mark resolved", exact: true }).click();
  await expect(page.getByText("No open requests.")).toBeVisible();
});
