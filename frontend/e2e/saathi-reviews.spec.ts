import { expect, test } from "@playwright/test";

test("Saathi staff can draft a video and an independent reviewer can approve it", async ({ page }) => {
  let actor = "author";
  let record: Record<string, unknown> | undefined;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: actor, email: actor + "@example.com", name: actor, role: "admin",
    organization_id: null, mfa_enabled: true,
  }}));
  await page.route("**/api/v1/companion/video-reviews", async (route) => {
    if (route.request().method() === "GET") {
      return route.fulfill({ json: record ? [record] : [] });
    }
    const fields = route.request().postDataJSON();
    expect(fields.version).toBe(1);
    expect(fields.youtube_id).toBe("abc-def_123");
    record = { ...fields, id: "fixture", author_id: actor, approval_state: "draft" };
    return route.fulfill({ status: 201, json: record });
  });
  await page.route("**/api/v1/companion/video-reviews/fixture", async (route) => {
    const review = route.request().postDataJSON();
    expect(review.decision).toBe("approved");
    expect(review.qualification).toBe("Fixture credential");
    expect(review.review_due_at).toMatch(/2035/);
    record = { ...record, approval_state: "approved", reviewed_at: "2034-01-01T00:00:00Z", review_due_at: review.review_due_at };
    return route.fulfill({ json: record });
  });

  await page.goto("/app/saathi-reviews");
  await page.getByRole("button", { name: "New video draft" }).click();
  await page.getByLabel("Video name").fill("training-fixture");
  await page.getByLabel("Title").fill("Training fixture");
  await page.getByLabel("Summary").fill("Synthetic browser test");
  await page.getByLabel("YouTube video ID").fill("abc-def_123");
  await page.getByLabel("Source URL").fill("https://example.org/source");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Awaiting a different administrator’s review.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Record decision" })).toHaveCount(0);

  actor = "reviewer";
  await page.reload();
  await page.getByRole("button", { name: "Record decision" }).click();
  await page.getByLabel("Reviewer qualification").fill("Fixture credential");
  await page.getByLabel("Next review date and time (local)").fill("2035-06-10T12:00");
  await page.getByRole("button", { name: "Save decision" }).click();
  await expect(page.getByText("Version 1 of Training fixture was approved.")).toBeVisible();
});
