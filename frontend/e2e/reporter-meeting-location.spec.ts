import { expect, test } from "@playwright/test";

test("private tracking submits a separate meeting point and retries the same request", async ({ page }) => {
  const path = "**/api/v1/public/track/TRK-MEETING-FIXTURE";
  await page.route(path, (route) => route.fulfill({ json: {
    status: "submitted", created_at: "2026-01-01T12:00:00Z", timeline: [],
    incident_location: { latitude: 13.63, longitude: 79.41 },
  } }));
  const attempts: Record<string, unknown>[] = [];
  await page.route(path + "/meeting-location", (route) => {
    attempts.push(route.request().postDataJSON());
    return attempts.length === 1
      ? route.fulfill({ status: 503, json: { detail: "Temporary save failure" } })
      : route.fulfill({ json: { status: "received" } });
  });
  await page.goto("/track/TRK-MEETING-FIXTURE");
  await page.getByLabel("Landmark or entrance").fill("Synthetic north entrance");
  const send = page.getByRole("button", { name: "Send location update" });
  await send.click();
  await expect(page.getByText("Temporary save failure")).toBeVisible();
  await send.click();
  await expect(page.getByText("Location update sent for dispatch review.")).toBeVisible();
  expect(attempts).toHaveLength(2);
  expect(attempts[1]).toEqual(attempts[0]);
  expect(attempts[1]).toMatchObject({ landmark: "Synthetic north entrance", latitude: null, longitude: null });
});
