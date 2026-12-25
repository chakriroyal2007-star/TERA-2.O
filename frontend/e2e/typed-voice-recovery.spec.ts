import { expect, test } from "@playwright/test";

test("typed recovery uses voice review and submits after extraction fails", async ({ page }) => {
  const source = "Synthetic incident at the station. Number of people needing help is unknown.";
  await page.route("**/api/v1/voice/extract", (route) =>
    route.fulfill({ status: 503, json: { detail: "Synthetic extraction failure" } }));
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/v1/incidents", (route) => {
    submitted = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: {
      id: "fixture", case_id: "FIXTURE", tracking_code: "TRK-FIXTURE", pdf_url: "",
    }});
  });
  await page.goto("/report/voice");
  await page.getByText("Type or paste emergency details", { exact: true }).click();
  await page.getByLabel("Describe the emergency").fill(source);
  await page.getByRole("button", { name: "Review typed report" }).click();
  await expect(page.getByText("Auto-fill is unavailable", { exact: false })).toBeVisible();
  await expect(page.locator(".transcript-textarea")).toHaveValue(source);
  await page.getByPlaceholder("e.g. Near Bus Stand, Tirupati").fill("Synthetic station entrance");
  await page.getByLabel("Latitude (optional)").fill("13.123456");
  await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
  await expect(page.getByText("Enter both coordinates within their valid ranges, or clear both values.")).toBeVisible();
  expect(submitted).toBeUndefined();
  await page.getByLabel("Longitude (optional)").fill("79.654321");
  await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
  await expect.poll(() => submitted).toMatchObject({
    description: source, guided_source_text: source, guided_text_source: "typed",
    address: "Synthetic station entrance", casualties_count: null, latitude: 13.123456, longitude: 79.654321,
  });
  expect(submitted).not.toHaveProperty("recording_id");
  expect(submitted).not.toHaveProperty("severity");
});

test("same-tab reload restores typed and reviewed fields with the original retry key", async ({ page }) => {
  const text = "Synthetic report: two people were involved and both are safe.";
  await page.route("**/api/v1/voice/extract", (route) => route.fulfill({ json: {
    category: "road_collision", description: text, location_text: "Unconfirmed spoken address",
    detected_language: "en", affected_people: 0, assistance_needed: 0, safe_people: 2, total_people: 2,
  }}));
  const attempts: Record<string, unknown>[] = [];
  await page.route("**/api/v1/incidents", (route) => {
    attempts.push(route.request().postDataJSON());
    return attempts.length === 1
      ? route.fulfill({ status: 503, json: { detail: "Simulated transient response loss" } })
      : route.fulfill({ status: 201, json: { id: "fixture", case_id: "FIXTURE", tracking_code: "TRK-FIXTURE", pdf_url: "" } });
  });

  await page.goto("/report");
  await page.getByLabel("Who are you reporting for? (optional)").selectOption("nearby");
  await page.getByLabel("Address or nearby landmark").fill("Selected station entrance");
  await page.getByLabel("Latitude (optional)").fill("13.123456");
  await page.getByLabel("Longitude (optional)").fill("79.654321");
  await page.getByRole("button", { name: /Voice Report/ }).click();
  await page.getByText("Type or paste emergency details", { exact: true }).click();
  await page.getByLabel("Describe the emergency").fill(text);
  await page.reload();
  await expect(page.getByLabel("Describe the emergency")).toHaveValue(text);
  await expect(page.getByLabel("Who are you reporting for? (optional)")).toHaveValue("nearby");
  await page.getByRole("button", { name: "Review typed report" }).click();
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("0");
  await page.reload();
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("0");
  await expect(page.getByPlaceholder("e.g. Near Bus Stand, Tirupati")).toHaveValue("Selected station entrance");

  await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
  await expect(page.getByText("Simulated transient response loss")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
  await expect.poll(() => attempts.length).toBe(2);
  expect(attempts[1]).toMatchObject({
    idempotency_key: attempts[0].idempotency_key, casualties_count: 0, reporting_for: "nearby",
    address: "Selected station entrance", latitude: 13.123456, longitude: 79.654321,
  });
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem("tera-guided-report-draft"))).toBeNull();
});

test("live extraction fills the assistance count after an explicit safe-count confirmation", async ({ page }) => {
  test.skip(!process.env.TERA_E2E_URL, "Requires a seeded isolated local API");
  const source = "20 people accidneted 10 were self";
  await page.goto("/report/voice");
  await page.getByText("Type or paste emergency details", { exact: true }).click();
  await page.getByLabel("Describe the emergency").fill(source);
  await page.getByRole("button", { name: "Review typed report" }).click();
  await expect(page.getByLabel("Total people involved")).toHaveValue("20");
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("");
  await expect(page.locator(".transcript-textarea")).toHaveValue(source);

  await page.getByRole("button", { name: "Confirm 10 people are safe" }).click();
  await expect(page.getByLabel("Confirmed safe")).toHaveValue("10");
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("10");
  await expect(page.locator(".transcript-textarea")).toHaveValue(`${source}\nCorrection: 10 people are safe.`);
  await page.getByPlaceholder("e.g. Near Bus Stand, Tirupati").fill("Isolated voice confirmation drill");

  const response = page.waitForResponse((res) =>
    res.url().endsWith("/api/v1/incidents") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Confirm & Dispatch Emergency Report" }).click();
  const submitted = await response;
  expect(submitted.status()).toBe(201);
  expect(submitted.request().postDataJSON()).toMatchObject({ casualties_count: 10, guided_text_source: "typed" });
  const { id } = await submitted.json();

  await page.goto("/login");
  await page.getByLabel("Email address").fill("operator@example.com");
  await page.getByLabel("Password", { exact: true }).fill("test-passphrase-123");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app(?:\/.*)?$/);
  const voice = await page.request.get(`/api/v1/incidents/${id}/voice`);
  expect(voice.ok()).toBeTruthy();
  expect((await voice.json()).guided_intake).toMatchObject({ total_people: 20, safe_people: 10, assistance_needed: 10 });
});
