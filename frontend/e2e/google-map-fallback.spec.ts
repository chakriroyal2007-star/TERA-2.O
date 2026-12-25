import { expect, test, type Route } from "@playwright/test";

test("a stalled Google script falls back and can be retried without losing the pin", async ({ page }) => {
  test.skip(process.env.TERA_E2E_GOOGLE_MAPS !== "1", "Requires a local Vite server with a synthetic Google Maps browser key.");
  let googleRequests = 0;
  let stalledRequest: Route | undefined;
  await page.route("https://maps.googleapis.com/maps/api/js?*", async (route) => {
    googleRequests++;
    if (googleRequests === 1) stalledRequest = route;
    else await route.abort();
  });
  await page.route("https://services.arcgisonline.com/**", (route) => route.fulfill({
    contentType: "image/png",
    body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7ocAAAAASUVORK5CYII=", "base64"),
  }));
  await page.goto("/report/manual", { waitUntil: "domcontentloaded" });
  const latitude = page.getByLabel("Latitude (optional)");
  const longitude = page.getByLabel("Longitude (optional)");
  await latitude.fill("13.123456");
  await longitude.fill("79.654321");
  const view = page.getByLabel("Map view");
  await expect(view).toHaveValue("satellite", { timeout: 11000 });
  await expect(latitude).toHaveValue("13.123456");
  await expect(longitude).toHaveValue("79.654321");
  await expect(page.getByRole("link", { name: "Open Google Maps" })).toHaveAttribute("href", /13\.123456%2C79\.654321/);
  await stalledRequest?.abort();
  await view.selectOption("google");
  await expect.poll(() => googleRequests).toBe(2);
  await expect(view).toHaveValue("satellite");
  await expect(latitude).toHaveValue("13.123456");
  await expect(longitude).toHaveValue("79.654321");
});

test("failed satellite tiles fall back to a street map that can select and submit a pin", async ({ page }) => {
  await page.route("https://maps.googleapis.com/maps/api/js?*", (route) => route.abort());
  await page.route("https://services.arcgisonline.com/**", (route) => route.abort());
  await page.route(/https:\/\/[^/]+\.basemaps\.cartocdn\.com\//, (route) => route.fulfill({
    contentType: "image/png",
    body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7ocAAAAASUVORK5CYII=", "base64"),
  }));
  let submitted: unknown;
  await page.route("**/api/v1/incidents", (route) => {
    submitted = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: { id: "fixture", case_id: "FIXTURE", tracking_code: "TRK-FIXTURE" } });
  });

  await page.goto("/report/manual");
  const latitude = page.getByLabel("Latitude (optional)");
  const longitude = page.getByLabel("Longitude (optional)");
  await latitude.fill("13.123456");
  await longitude.fill("79.654321");
  await expect(page.getByLabel("Map view")).toHaveValue("street", { timeout: 12_000 });
  await expect(page.getByText("Satellite imagery could not load. Showing the street map.")).toBeVisible();
  await expect(latitude).toHaveValue("13.123456");
  await expect(longitude).toHaveValue("79.654321");

  await page.locator(".leaflet-container").click({ position: { x: 120, y: 120 } });
  await expect(latitude).not.toHaveValue("13.123456");
  await expect(longitude).not.toHaveValue("79.654321");
  const picked = { latitude: Number(await latitude.inputValue()), longitude: Number(await longitude.inputValue()) };
  expect(picked.latitude).toBeCloseTo(13.12, 1);
  expect(picked.longitude).toBeCloseTo(79.65, 1);
  await page.getByLabel("What is happening?").fill("Synthetic report for map fallback testing");
  await page.getByLabel("Address or nearby landmark").fill("Synthetic map fallback entrance");
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  await expect.poll(() => submitted).toMatchObject(picked);
});
