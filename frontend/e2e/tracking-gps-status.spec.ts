import { expect, test } from "@playwright/test";

test("tracking shows the last known GPS fix and withholds a stale ETA", async ({ page }) => {
  let stale = false;
  await page.route("**/api/v1/public/track/TRK-GPS-FIXTURE", (route) => route.fulfill({ json: {
    status: "en_route",
    created_at: "2026-01-01T12:00:00Z",
    timeline: [],
    eta_label: stale ? "ETA unavailable" : "4 min from recent GPS",
    eta_source: stale ? null : "live_road",
    distance_meters: stale ? null : 5000,
    route_polyline: stale ? [] : [[13.6, 79.4], [13.63, 79.41]],
    ambulance_location: {
      latitude: 13.6, longitude: 79.4, accuracy_meters: 12, stale,
      age_seconds: stale ? 90 : 4, location_at: "2026-01-01T12:03:00Z",
    },
    incident_location: { latitude: 13.63, longitude: 79.41 },
  } }));
  await page.goto("/track/TRK-GPS-FIXTURE");
  await expect(page.getByText("4 min from recent GPS", { exact: true })).toBeVisible();
  await expect(page.getByText("Estimated accuracy 12 m")).toBeVisible();
  await expect(page.getByText("Road distance to incident: 5.0 km")).toBeVisible();
  stale = true;
  await expect(page.getByText("Ambulance GPS is delayed. Showing the last known location.")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("ETA unavailable", { exact: true })).toBeVisible();
  await expect(page.getByText("4 min from recent GPS", { exact: true })).toHaveCount(0);
  await expect(page.getByText(/Road distance to incident/)).toHaveCount(0);
  await expect(page.getByText(/Last GPS update/)).toBeVisible();
});
