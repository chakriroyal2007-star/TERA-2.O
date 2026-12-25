import { expect, test } from "@playwright/test";

test.use({
  permissions: ["geolocation"],
  geolocation: { latitude: 13.123456, longitude: 79.654321, accuracy: 34 },
});

test("GPS stays separate from the emergency pin until the reporter confirms it", async ({ page }) => {
  let geocodingRequests = 0;
  await page.route("https://nominatim.openstreetmap.org/reverse?*", (route) => {
    geocodingRequests++;
    return route.fulfill({ json: { display_name: "Synthetic GPS position, Test district" } });
  });
  await page.route("**/api/v1/public/coverage?*", (route) => route.fulfill({ json: {
    covered: false, organizations: [],
  } }));
  await page.goto("/report/manual");
  const address = page.getByLabel("Address or nearby landmark");
  const latitude = page.getByLabel("Latitude (optional)");
  const longitude = page.getByLabel("Longitude (optional)");
  await address.fill("Selected entrance");
  await latitude.fill("12.25");
  await longitude.fill("78.25");

  const locate = page.getByRole("button", { name: "Find my GPS position" });
  await locate.click();
  await expect(page.getByText("GPS accuracy radius is about 34 m.", { exact: false })).toBeVisible();
  await expect(latitude).toHaveValue("12.25");
  await expect(longitude).toHaveValue("78.25");
  expect(geocodingRequests).toBe(0);
  await page.getByRole("button", { name: "Dismiss GPS position" }).click();
  await expect(longitude).toHaveValue("78.25");

  await locate.click();
  await page.getByRole("button", { name: "Use GPS as emergency location" }).click();
  await expect(latitude).toHaveValue("13.123456");
  await expect(longitude).toHaveValue("79.654321");
  await expect(address).toHaveValue("Selected entrance");
  await expect(page.getByText("Incident GPS accuracy radius is about 34 m.", { exact: false })).toBeVisible();
  await expect.poll(() => geocodingRequests).toBe(1);

  await page.getByRole("button", { name: /Voice Report/ }).click();
  await expect(page.getByText("Selected entrance", { exact: true })).toBeVisible();
  await expect(page.getByText("Incident GPS accuracy radius is about 34 m.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: /Manual Form/ }).click();
  await longitude.fill("79.654322");
  await expect(page.getByText("Incident GPS accuracy radius", { exact: false })).toHaveCount(0);
});

for (const mode of ["manual", "voice"] as const) {
  test(`${mode} intake shares meeting GPS independently of incident coordinates`, async ({ page }) => {
    let submitted: Record<string, unknown> | undefined;
    await page.route("**/api/v1/voice/extract", (route) => route.fulfill({ status: 503, json: { detail: "Fixture" } }));
    await page.route("**/api/v1/incidents", (route) => {
      submitted = route.request().postDataJSON();
      return route.fulfill({ status: 201, json: { id: "fixture", case_id: "FIXTURE", tracking_code: "TRK-FIXTURE", pdf_url: "" } });
    });
    await page.goto("/report/manual");
    await page.getByLabel("Address or nearby landmark").fill("Synthetic incident location");
    await page.getByLabel("Latitude (optional)").fill("12.25");
    await page.getByLabel("Longitude (optional)").fill("78.25");
    await page.getByLabel("Who are you reporting for? (optional)").selectOption("elsewhere");
    await page.getByLabel("Crew meeting landmark (optional)").fill("Side entrance");
    await page.getByRole("button", { name: "Find my GPS position" }).click();
    await expect(page.getByRole("button", { name: "Use GPS as emergency location" })).toHaveCount(0);
    await page.getByRole("button", { name: "Share GPS as a separate meeting point" }).click();

    if (mode === "voice") {
      await page.getByRole("button", { name: /Voice Report/ }).click();
      await page.getByText("Type or paste emergency details", { exact: true }).click();
      await page.getByLabel("Describe the emergency").fill("Synthetic emergency fixture with an independent meeting location.");
      await page.getByRole("button", { name: "Review typed report" }).click();
      await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
    } else {
      await page.getByLabel("What is happening?").fill("Synthetic emergency fixture with an independent meeting location.");
      await page.getByRole("button", { name: "Submit emergency report" }).click();
    }
    await expect.poll(() => submitted).toMatchObject({
      address: "Synthetic incident location", latitude: 12.25, longitude: 78.25, reporting_for: "elsewhere",
      reporter_meeting_location: { landmark: "Side entrance", latitude: 13.123456, longitude: 79.654321 },
    });
  });
}

test("quick SOS includes an optional reporting context", async ({ page }) => {
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/v1/public/incidents", (route) => {
    submitted = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: { case_id: "FIXTURE", tracking_code: "TRK-SOS-FIXTURE" } });
  });
  await page.goto("/report/sos");
  await page.getByLabel("Who are you reporting for? (optional)").selectOption("self");
  await page.getByLabel("Emergency address or landmark").fill("Synthetic entrance");
  await page.getByLabel("What happened?").fill("Synthetic emergency report for the browser test.");
  await page.getByRole("button", { name: "Send SOS report" }).click();
  await expect(page.getByRole("link", { name: "Track this report" })).toBeVisible();
  expect(submitted).toMatchObject({ reporting_for: "self", address: "Synthetic entrance" });
});
