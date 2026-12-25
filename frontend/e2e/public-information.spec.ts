import { expect, test } from "@playwright/test";

test("public information routes are reachable from the homepage and work on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "TERA information" });
  for (const [link, url, heading] of [
    ["How it works", "/how-it-works", "How TERA works"],
    ["Partners", "/partners", "Pilot partners"],
    ["Support", "/support", "Help with TERA"],
    ["Privacy", "/privacy", "Privacy in TERA"],
    ["Pilot terms", "/terms", "Pilot terms of use"],
    ["TERA Saathi", "/saathi", "TERA Saathi"],
  ]) {
    await nav.getByRole("link", { name: link, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(url + "$"));
    await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Call 112", exact: true })).toHaveAttribute("href", "tel:112");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  }
});

test("Saathi lists reviewed videos and explains when the offline guide is unavailable", async ({ page }) => {
  await page.route("**/api/v1/companion/videos?*", (route) => route.fulfill({ json: { videos: [] } }));
  await page.route("**/api/v1/companion/offline-guide", (route) => route.fulfill({ status: 404, json: {} }));
  await page.goto("/saathi");
  await page.getByText("Reviewed educational videos", { exact: true }).click();
  await expect(page.getByText("No reviewed videos are available in this language.")).toBeVisible();
  await page.getByRole("button", { name: "Download offline guide (English)" }).click();
  await expect(page.getByText("No reviewed guide is currently approved for download.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open private tracking" })).toHaveAttribute("href", "/track");
});
