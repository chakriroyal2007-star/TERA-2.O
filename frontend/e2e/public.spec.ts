import { test, expect } from "@playwright/test";
test("landing and reporting are accessible on desktop and mobile", async ({
  page,
}) => {
  await page.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "open" } }));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: /Every second/ }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Report an emergency", exact: true })
    .click();
  await expect(
    page.getByLabel("What is happening?"),
  ).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    page.getByRole("button", { name: "Submit emergency report" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});

test("preview keeps reporting, voice and SOS forms closed and offers 112 and tracking", async ({ page }) => {
  await page.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "preview" } }));
  for (const path of ["/report", "/report/manual", "/report/voice", "/report/sos"]) {
    await page.goto(path);
    await expect(page.getByText("TERA is in preview. New emergency reports are closed.", { exact: false })).toBeVisible();
    await expect(page.getByRole("link", { name: "call 112" })).toHaveAttribute("href", "tel:112");
    await expect(page.getByRole("link", { name: "Track an existing report" })).toHaveAttribute("href", "/track");
    await expect(page.getByRole("button", { name: /submit emergency report|start recording|send sos report/i })).toHaveCount(0);
  }
  await page.goto("/safety");
  await expect(page.getByText("TERA is in preview. New emergency reports are closed.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start SOS" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Open safety check-ins/i })).toBeVisible();
});

test("a failed availability check exposes call and tracking access without opening intake", async ({ page }) => {
  await page.route("**/api/v1/public/intake-status", route => route.abort());
  await page.goto("/report");
  await expect(page.getByText("TERA cannot confirm that it can receive new emergency reports.", { exact: false })).toBeVisible();
  await expect(page.getByRole("link", { name: "call 112" })).toHaveAttribute("href", "tel:112");
  await expect(page.getByRole("button", { name: "Submit emergency report" })).toHaveCount(0);
});
test("public reporting persists across a page reload", async ({ page }) => {
  test.skip(
    !process.env.TERA_E2E_URL,
    "Requires an isolated backend, PostgreSQL, Redis and SMTP deployment",
  );
  await page.goto("/report");
  await page
    .getByLabel("What is happening?")
    .fill("Isolated Playwright acceptance test report");
  await page
    .getByLabel("Address or nearby landmark")
    .fill("Browser test fixture location");
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  await page.getByRole("link", { name: "Track My Incident Status", exact: true }).click();
  await expect(page).toHaveURL(/\/track\/TRK-/);
  const url = page.url();
  await expect(page.getByText("Report received", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Report received", { exact: true })).toBeVisible();
  expect(page.url()).toBe(url);
});

test("landing role links open sign-in without submitting credentials", async ({ page }) => {
  let attempts = 0;
  await page.route("**/api/v1/auth/login", (route) => {
    attempts++;
    return route.fulfill({ status: 400, json: { detail: "Unexpected sign-in attempt" } });
  });
  await page.goto("/");
  await page.getByRole("link", { name: /Sign in as Operator/ }).click();
  await expect(page).toHaveURL(/\/login\?role=operator$/);
  await expect(page.getByLabel("Email address")).toBeVisible();
  expect(attempts).toBe(0);
});
