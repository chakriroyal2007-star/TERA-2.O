import { expect, test } from "@playwright/test";

test("a citizen creates, opens and revokes a limited status link", async ({ page, context }) => {
  const code = "TRK-SHARE-FIXTURE";
  const token = "a".repeat(43);
  const id = "bf92fa3c-8f77-4c84-b217-2a638b97bd47";
  const metadata = { id, created_at: "2026-01-01T12:00:00Z", expires_at: "2026-01-02T12:00:00Z" };
  let active = false;
  const path = "**/api/v1/public/track/" + code;
  await context.route(path, (route) => route.fulfill({ json: {
    case_id: "TERA-FIXTURE", status: "reported", created_at: metadata.created_at, timeline: [],
  } }));
  await context.route("**/api/v1/account/tracking/TERA-FIXTURE/emergency-contacts", (route) => route.fulfill({ json: {
    available: [{ name: "Trusted contact", phone: "+919000000100" }],
  } }));
  await context.route(path + "/shares", (route) => {
    if (route.request().method() === "POST") {
      active = true;
      return route.fulfill({ status: 201, json: { ...metadata, token } });
    }
    return route.fulfill({ json: active ? [metadata] : [] });
  });
  await context.route(path + "/shares/" + id, (route) => {
    active = false;
    return route.fulfill({ json: { status: "revoked" } });
  });
  await context.route("**/api/v1/public/shared-tracking", (route) => {
    expect(route.request().postDataJSON()).toEqual({ token });
    return active
      ? route.fulfill({ json: { case_id: "TERA-FIXTURE", status: "reported" } })
      : route.fulfill({ status: 404, json: { detail: "This status link is unavailable" } });
  });

  await page.goto("/track/" + code);
  await page.getByRole("button", { name: "Manage share links" }).click();
  await page.getByRole("button", { name: "Create status link" }).click();
  const link = page.getByLabel("Status link", { exact: true });
  await expect(link).toHaveValue(new RegExp("/track/shared#" + token + "$"));
  await page.getByRole("button", { name: "Choose a saved emergency contact" }).click();
  await page.getByLabel("Saved emergency contact").selectOption({ label: "Trusted contact" });
  await expect(page.getByLabel("Family phone number")).toHaveValue("+919000000100");
  const draft = await page.getByRole("link", { name: "Open SMS draft" }).getAttribute("href");
  expect(decodeURIComponent(draft!)).toContain("sms:+919000000100");
  expect(decodeURIComponent(draft!)).toContain("/track/shared#" + token);
  expect(decodeURIComponent(draft!)).not.toContain(code);

  const recipient = await context.newPage();
  await recipient.goto(await link.inputValue());
  await expect(recipient.getByRole("heading", { name: "Case TERA-FIXTURE" })).toBeVisible();
  await expect(recipient.getByText("Report received", { exact: true })).toBeVisible();
  await expect(recipient.getByText(code)).toHaveCount(0);
  await expect(recipient.getByRole("button", { name: "Send update" })).toHaveCount(0);
  await page.getByRole("button", { name: /Revoke link created/ }).click();
  await expect(link).toHaveCount(0);
  await recipient.reload();
  await expect(recipient.getByText("This status link is unavailable")).toBeVisible();
  await expect(recipient.getByText("Case TERA-FIXTURE")).toHaveCount(0);
});

test("a citizen can retry private-link replacement after a lost response", async ({ page }) => {
  const oldCode = "TRK-OLD-FIXTURE";
  const newCode = "TRK-NEW-FIXTURE";
  const oldPath = "**/api/v1/public/track/" + oldCode;
  const fixture = { status: "reported", timeline: [], tracking_expires_at: "2026-02-01T12:00:00Z" };
  const keys: string[] = [];
  await page.route(oldPath, (route) => keys.length
    ? route.fulfill({ status: 404, json: { detail: "Tracking code not found" } })
    : route.fulfill({ json: fixture }));
  await page.route("**/api/v1/public/track/" + newCode, (route) => route.fulfill({ json: fixture }));
  await page.route(oldPath + "/rotate", (route) => {
    keys.push(route.request().postDataJSON().request_key);
    return keys.length === 1
      ? route.fulfill({ status: 503, json: { detail: "Synthetic response loss" } })
      : route.fulfill({ json: { tracking_code: newCode, expires_at: fixture.tracking_expires_at } });
  });
  await page.goto("/track/" + oldCode);
  await page.getByRole("button", { name: "Replace private tracking link" }).click();
  await page.getByRole("button", { name: "Confirm replacement" }).click();
  await expect(page.getByText("Synthetic response loss")).toBeVisible();
  await page.getByRole("button", { name: "Retry replacement" }).click();
  await expect(page).toHaveURL(new RegExp("/track/" + newCode + "$"));
  await expect(page.getByText(newCode, { exact: true })).toBeVisible();
  expect(keys).toHaveLength(2);
  expect(keys[0]).toEqual(keys[1]);
});

test("a signed-in reporter saves a case and recovers it from the tracking page", async ({ page }) => {
  const code = "TRK-RECOVERY-OLD-FIXTURE";
  const replacement = "TRK-RECOVERED-FIXTURE";
  const caseId = "TERA-RECOVERY-FIXTURE";
  const fixture = { status: "reported", case_id: caseId, created_at: "2026-01-01T12:00:00Z", timeline: [] };
  let saved = false;
  await page.route("**/api/v1/public/track/" + code, (route) => route.fulfill({ json: fixture }));
  await page.route("**/api/v1/public/track/" + code + "/save-to-account", (route) => {
    saved = true;
    return route.fulfill({ json: { status: "saved", case_id: caseId } });
  });
  await page.route("**/api/v1/account/tracking", (route) => route.fulfill({ json: saved ? [fixture] : [] }));
  await page.route("**/api/v1/account/tracking/recover", (route) => {
    expect(route.request().postDataJSON()).toEqual({ case_id: caseId });
    return route.fulfill({ json: { tracking_code: replacement } });
  });
  await page.route("**/api/v1/public/track/" + replacement, (route) => route.fulfill({ json: fixture }));

  await page.goto("/track/" + code);
  await page.getByRole("button", { name: "Save case to my account" }).click();
  await expect(page.getByText(`Case ${caseId} is saved to your account.`)).toBeVisible();
  await page.goto("/track");
  await page.getByRole("button", { name: "Find saved cases" }).click();
  await page.getByLabel("Choose a recent saved case").selectOption(caseId);
  await page.getByRole("button", { name: "Recover tracking link" }).click();
  await expect(page).toHaveURL(new RegExp("/track/" + replacement + "$"));
  await expect(page.getByText(replacement, { exact: true })).toBeVisible();
});
