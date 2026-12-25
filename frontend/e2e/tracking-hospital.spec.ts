import { expect, test } from "@playwright/test";

test("private tracking distinguishes pending, confirmed and expired hospital destinations", async ({ page }) => {
  let phase = "pending";
  await page.route("**/api/v1/public/track/TRK-HOSPITAL-FIXTURE", (route) => route.fulfill({ json: {
    status: "active", created_at: "2026-01-01T12:00:00Z", timeline: [],
    hospital_coordination: {
      destinations: phase === "confirmed" ? [{ name: "Synthetic Hospital", city: "Test district", status: "accepted" }] : [],
      awaiting_response: phase === "pending",
      needs_confirmation: phase === "expired",
    },
  } }));
  await page.goto("/track/TRK-HOSPITAL-FIXTURE");
  await expect(page.getByText("Awaiting a hospital response.")).toBeVisible();
  await expect(page.getByText("Synthetic Hospital", { exact: true })).toHaveCount(0);
  phase = "confirmed";
  await page.reload();
  await expect(page.getByText("Synthetic Hospital", { exact: true })).toBeVisible();
  await expect(page.getByText(/Referral accepted/)).toBeVisible();
  phase = "expired";
  await page.reload();
  await expect(page.getByText("A hospital destination needs confirmation from dispatch.")).toBeVisible();
  await expect(page.getByText("Synthetic Hospital", { exact: true })).toHaveCount(0);
});

test("private tracking downloads the limited incident summary", async ({ page }) => {
  const code = "TRK-SUMMARY-FIXTURE";
  const path = "**/api/v1/public/track/" + code;
  await page.route(path, (route) => route.fulfill({ json: {
    status: "verified", timeline: [], created_at: "2026-01-01T12:00:00Z",
  } }));
  await page.route(path + "/report", (route) => route.fulfill({
    contentType: "application/pdf",
    headers: { "Content-Disposition": 'attachment; filename="CASE-FIXTURE-summary.pdf"' },
    body: "%PDF-1.4\n%%EOF\n",
  }));
  await page.goto("/track/" + code);
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download incident summary" }).click();
  expect((await download).suggestedFilename()).toBe("CASE-FIXTURE-summary.pdf");
});

test("summary verification sends only the locally computed PDF fingerprint", async ({ page }) => {
  const { createHash } = await import("node:crypto");
  const bytes = Buffer.from("%PDF-1.4\n%%EOF\n");
  const checksum = createHash("sha256").update(bytes).digest("hex");
  const path = "**/api/v1/public/track/TRK-VERIFY-FIXTURE";
  await page.route(path, (route) => route.fulfill({ json: { status: "verified", timeline: [] } }));
  await page.route(path + "/report/verify", (route) => {
    expect(route.request().postDataJSON()).toEqual({ sha256: checksum });
    return route.fulfill({ json: { matches: true, issued_at: "2026-01-01T12:00:00Z" } });
  });
  await page.goto("/track/TRK-VERIFY-FIXTURE");
  await page.getByText("Verify an incident summary PDF", { exact: true }).click();
  await page.getByLabel("Choose the downloaded PDF").setInputFiles({
    name: "summary.pdf", mimeType: "application/pdf", buffer: bytes,
  });
  await page.getByRole("button", { name: "Verify PDF" }).click();
  await expect(page.getByText(/This file matches a summary TERA issued/)).toBeVisible();
});
