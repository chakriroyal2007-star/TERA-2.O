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

test("report-only preview offers the emergency call before report intake", async ({ page }) => {
  await page.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "report_only" } }));
  await page.goto("/");
  const hero = page.locator(".hero");
  await expect(hero.getByText(/Emergency dispatch is unavailable/)).toBeVisible();
  await expect(hero.locator(".hero-actions a").first()).toHaveAttribute("href", "tel:112");
  await expect(hero.getByRole("link", { name: "Quick SOS" })).toHaveCount(0);
  await page.goto("/report/sos");
  await expect(page.getByRole("button", { name: "Save report", exact: true })).toBeVisible();
});

test("preview allows manual and Quick SOS drafts while intake is closed", async ({ page }) => {
  await page.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "preview" } }));
  for (const path of ["/report", "/report/manual", "/report/sos"]) {
    await page.goto(path);
    await expect(page.getByText("TERA is in preview. New emergency reports are closed.", { exact: false })).toBeVisible();
    await expect(page.getByRole("link", { name: "call 112" }).first()).toHaveAttribute("href", "tel:112");
    const quick = path === "/report/sos";
    const description = page.getByLabel(quick ? "What happened?" : "What is happening?");
    const address = page.getByLabel(quick ? "Emergency address or landmark" : "Address or nearby landmark");
    await description.fill("Example incident for testing");
    await address.fill("Training Road junction");
    await expect(description).toHaveValue("Example incident for testing");
    await expect(address).toHaveValue("Training Road junction");
    await expect(page.getByRole("button", { name: quick ? "Send SOS report" : "Submit emergency report" })).toBeDisabled();
  }
  await page.goto("/report/voice");
  await expect(page.getByRole("button", { name: "Start Recording" })).toBeDisabled();
  await page.goto("/safety");
  await expect(page.getByRole("button", { name: "Start SOS" })).toBeDisabled();
  await expect(page.getByRole("link", { name: /Open safety check-ins/i })).toBeVisible();
});

test("a failed availability check leaves the manual draft editable", async ({ page }) => {
  await page.route("**/api/v1/public/intake-status", route => route.abort());
  await page.goto("/report");
  await expect(page.getByText("TERA cannot confirm that it can receive new emergency reports.", { exact: false })).toBeVisible();
  await expect(page.getByRole("link", { name: "call 112" }).first()).toHaveAttribute("href", "tel:112");
  await page.getByLabel("What is happening?").fill("Example incident for testing");
  await expect(page.getByLabel("What is happening?")).toHaveValue("Example incident for testing");
  await expect(page.getByRole("button", { name: "Submit emergency report" })).toBeDisabled();
});

test("Quick SOS restores an unconfirmed receipt after reloading with intake closed", async ({ page }) => {
  let state = "open";
  let submittedKey = "";
  let submissions = 0;
  await page.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state } }));
  await page.route("**/api/v1/public/incidents", route => {
    submissions++;
    submittedKey = route.request().postDataJSON().idempotency_key;
    return route.abort();
  });
  await page.route("**/api/v1/public/incident-receipts", route => {
    expect(route.request().postDataJSON()).toEqual({ idempotency_key: submittedKey });
    return route.fulfill({ json: { case_id: "TERA-TEST-SOS", tracking_code: "TRK-synthetic", intake_coverage: "outside" } });
  });
  await page.goto("/report/sos");
  await page.getByLabel("Emergency address or landmark").fill("Synthetic entrance");
  await page.getByLabel("What happened?").fill("Synthetic connection loss drill");
  await page.getByRole("button", { name: "Send SOS report" }).click();
  await expect(page.getByRole("button", { name: "Check last SOS receipt" })).toBeEnabled();
  expect(submissions).toBe(1);

  state = "preview";
  await page.reload();
  await expect(page.getByText(/New emergency reports are closed/)).toBeVisible();
  await expect(page.getByLabel("What happened?")).toHaveValue("");
  await page.getByRole("button", { name: "Check last SOS receipt" }).click();
  await expect(page.getByText("Case TERA-TEST-SOS")).toBeVisible();
  await expect(page.getByRole("link", { name: "Track this report" })).toHaveAttribute("href", "/track/TRK-synthetic");
  expect(submissions).toBe(1);
});

test("a saved SOS reference recovers a receipt in a fresh browser session", async ({ browser }) => {
  const previous = await browser.newContext();
  const fresh = await browser.newContext();
  try {
    const original = await previous.newPage();
    let submittedKey = "";
    await original.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "open" } }));
    await original.route("**/api/v1/public/incidents", route => {
      submittedKey = route.request().postDataJSON().idempotency_key;
      return route.abort();
    });
    await original.goto("/report/sos");
    await original.getByText("Recover a receipt after closing this tab", { exact: true }).click();
    const reference = await original.getByLabel("Reference for this SOS").inputValue();
    await original.getByLabel("Emergency address or landmark").fill("Synthetic entrance");
    await original.getByLabel("What happened?").fill("Synthetic lost response.");
    await original.getByRole("button", { name: "Send SOS report" }).click();
    await expect(original.getByRole("button", { name: "Check last SOS receipt" })).toBeEnabled();
    expect(reference).toBe(submittedKey);
    await previous.close();

    const reopened = await fresh.newPage();
    await reopened.route("**/api/v1/public/intake-status", route => route.fulfill({ json: { state: "preview" } }));
    await reopened.route("**/api/v1/public/incidents", () => { throw new Error("Receipt recovery submitted a new report"); });
    await reopened.route("**/api/v1/public/incident-receipts", route => {
      expect(route.request().postDataJSON()).toEqual({ idempotency_key: reference });
      return route.fulfill({ json: { case_id: "TERA-TEST-SOS", tracking_code: "TRK-synthetic" } });
    });
    await reopened.goto("/report/sos");
    await reopened.getByText("Recover a receipt after closing this tab", { exact: true }).click();
    await reopened.getByLabel("Previously saved reference").fill(reference);
    await reopened.getByRole("button", { name: "Check saved reference" }).click();
    await expect(reopened.getByText("Case TERA-TEST-SOS")).toBeVisible();
  } finally {
    await previous.close();
    await fresh.close();
  }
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

test("companion accepts a no-incident report and follows training questions", async ({ page }) => {
  test.skip(!process.env.TERA_E2E_URL, "Requires an isolated local backend");
  await page.goto("/report/manual");
  await page.getByLabel("Emergency Category").selectOption("other");
  await page.getByLabel("What is happening?").fill("Nothing happened.");
  await page.getByLabel("Address or nearby landmark").fill("Training area");
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  await page.getByRole("button", { name: "Launch AI First-Aid Companion" }).click();
  const companion = page.getByRole("dialog", { name: "TERA AI Emergency Companion" });
  const panel = companion.locator("aside");
  await companion.getByRole("button", { name: "Mute", exact: true }).click();
  await expect(companion.getByText(/there's no emergency/i)).toBeVisible();
  await expect(companion.getByText(/how many people currently need help/i)).toHaveCount(0);

  const ask = async (message: string) => {
    await companion.getByPlaceholder("Type an update or answer…").fill(message);
    await companion.getByRole("button", { name: "Send message" }).click();
  };

  await ask("How do I do CPR?");
  await expect(companion.getByText("Is this for an adult, a child, or a baby?")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Play recommended video" })).toHaveCount(0);
  await ask("an adult");
  await expect(panel.getByRole("heading", { name: "Hands-Only CPR demonstration" })).toBeVisible();
  await page.route("https://www.youtube-nocookie.com/embed/zuJkRpJ7Fxg?*", (route) =>
    route.fulfill({ contentType: "text/html", body: "<p>Publisher player handoff</p>" }),
  );
  await panel.getByRole("button", { name: "Play recommended video" }).click();
  await expect(panel.frameLocator("iframe").getByText("Publisher player handoff")).toBeVisible();
  await expect(panel.locator("iframe")).toHaveAttribute("src", /zuJkRpJ7Fxg.*autoplay=1/);

  await companion.getByLabel("Companion language").selectOption("hi");
  await ask("आग कैसे बुझाएं?");
  await expect(companion.getByText("आपके सवाल की जानकारी बगल के पैनल में है।")).toBeVisible();
  await expect(panel.getByRole("heading", { name: "How to use a fire extinguisher" })).toBeVisible();
  await expect(panel.getByText("Audio in English")).toBeVisible();
  await companion.getByLabel("Companion language").selectOption("en");
  await ask("they were unable to breath");
  await expect(companion.getByText("Are they awake and responding to you right now?")).toBeVisible();
  await ask("what to do");
  await expect(companion.getByText(/call 112 in India immediately/i).last()).toBeVisible();
  await ask("no how to identify");
  await expect(companion.getByText(/occasional gasps are abnormal/i).first()).toBeVisible();
  await ask("no");
  await expect(companion.getByText("Are they breathing normally, only gasping, or taking no breaths?")).toBeVisible();
});
