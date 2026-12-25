import { expect, test } from "@playwright/test";

test("voice count correction preserves the selected pin and passes zero to the manual form", async ({ page }) => {
  const first = "Twenty people were in an accident. Twelve people are safe.";
  const corrected = "Twenty people were in an accident. Correction: twenty people are safe.";
  const baseline = {
    category: "road_collision", description: first, location_text: "Unverified spoken landmark",
    total_people: 20, safe_people: 12, assistance_needed: 8, affected_people: 8,
    severity: "high", follow_up_questions: [],
  };
  await page.addInitScript(() => localStorage.setItem("tera-voice-draft", "voice-fixture"));
  await page.route("**/api/v1/speech/recordings/voice-fixture", (route) =>
    route.fulfill({ json: { incident_id: null } }));
  await page.route("**/api/v1/speech/transcripts/voice-fixture", (route) =>
    route.fulfill({ json: { original_transcript: first, detected_language: "en", provider: "fixture", extraction: baseline } }));
  await page.route("**/api/v1/speech/transcripts/voice-fixture/correct", (route) => {
    expect(route.request().postDataJSON()).toEqual({ corrected_transcript: corrected, expected_revision: 0 });
    return route.fulfill({ json: {
      transcript_revision: 1,
      correction_history: [{
        revision: 1, created_at: "2026-12-20T00:00:00Z", source: "review",
        previous_text: first, corrected_text: corrected,
      }],
      extraction: {
        ...baseline, description: corrected, safe_people: 20, assistance_needed: 0, affected_people: 0, severity: "medium",
      },
    } });
  });
  let payload: Record<string, unknown> | undefined;
  await page.route("**/api/v1/incidents", (route) => {
    payload = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: { id: "fixture", case_id: "FIXTURE", tracking_code: "TRK-FIXTURE", pdf_url: "" } });
  });

  await page.goto("/report");
  await page.getByLabel("Address or nearby landmark").fill("Selected entrance and pickup");
  await page.getByLabel("Latitude (optional)").fill("13.123456");
  await page.getByLabel("Longitude (optional)").fill("79.654321");
  await page.getByRole("button", { name: /Voice Report/ }).click();
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("8");
  await expect(page.getByPlaceholder("e.g. Near Bus Stand, Tirupati")).toHaveValue("Selected entrance and pickup");
  await page.locator("textarea.transcript-textarea").fill(corrected);
  await page.getByRole("button", { name: "Re-extract corrected transcript" }).click();
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("0");
  await expect(page.getByPlaceholder("e.g. Near Bus Stand, Tirupati")).toHaveValue("Selected entrance and pickup");

  await page.getByText("Transcript correction history", { exact: true }).click();
  await page.getByText(/^Revision 1/).click();
  await expect(page.getByText("Previous text", { exact: true })).toBeVisible();
  await expect(page.getByText("Corrected text", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: /Manual Form/ }).click();
  await expect(page.getByLabel("People requiring assistance")).toHaveValue("0");
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  await expect.poll(() => payload).toMatchObject({
    casualties_count: 0, severity: "medium", address: "Selected entrance and pickup",
    latitude: 13.123456, longitude: 79.654321,
  });
});
