import { chromium, expect, test } from "@playwright/test";

const scenarios = [
  { wav: process.env.TERA_E2E_MICROPHONE_WAV, landmark: "Maple Bridge", total: 20, safe: 10 },
  { wav: process.env.TERA_E2E_MICROPHONE_VARIANT_WAV, landmark: "Oak Street", total: 16, safe: 3 },
];

for (const { wav, landmark, total, safe } of scenarios) {
  test(`record and transcribe the ${landmark} report with local Whisper`, async () => {
    const url = process.env.TERA_E2E_URL;
    const assistance = total - safe;
    test.skip(!url || !wav, "Requires the isolated local speech server and a synthetic microphone WAV");
    test.setTimeout(90_000);
    const origin = new URL(url!).origin;
    const browser = await chromium.launch({
      channel: process.env.PLAYWRIGHT_CHANNEL,
      args: [
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
        `--use-file-for-fake-audio-capture=${wav}%noloop`,
      ],
    });
    try {
      const context = await browser.newContext({ baseURL: url, permissions: ["microphone"] });
      await context.route("**/*", (route) =>
        new URL(route.request().url()).origin === origin ? route.continue() : route.abort(),
      );
      const page = await context.newPage();
      await page.goto("/report/voice");
      await expect(page.getByText("Server-based voice recognition ready")).toBeVisible();
      await page.getByLabel("Spoken language selector").selectOption("en");
      await page.getByRole("button", { name: "Start Recording" }).click();
      await expect.poll(async () => {
        const timer = await page.locator(".live-timer").textContent();
        const [minutes, seconds] = (timer || "0:0").split(":").map(Number);
        return minutes * 60 + seconds;
      }, { timeout: 20_000 }).toBeGreaterThanOrEqual(12);
      const transcription = page.waitForResponse((response) => response.url().endsWith("/api/v1/voice/transcribe"));
      await page.getByRole("button", { name: "Done" }).click();
      const result = await transcription;
      expect(result.status()).toBe(200);
      const recognized = await result.json();
      expect(recognized.provider).toBe("local-whisper");
      expect(recognized.transcript).toMatch(new RegExp(landmark, "i"));
      await expect(page.getByPlaceholder("e.g. Near Bus Stand, Tirupati")).toHaveValue(new RegExp(landmark, "i"));
      await expect(page.getByLabel("Total people involved")).toHaveValue(String(total));
      await expect(page.getByRole("spinbutton", { name: "Confirmed safe", exact: true })).toHaveValue(String(safe));
      await expect(page.getByLabel("People requiring assistance")).toHaveValue(String(assistance));

      await page.reload();
      await expect(page.locator(".transcript-textarea")).toHaveValue(recognized.transcript);
      await expect(page.getByLabel("People requiring assistance")).toHaveValue(String(assistance));
      await page.getByPlaceholder("e.g. Near Bus Stand, Tirupati").fill(`${landmark} test entrance`);
      await expect(page.getByLabel("Map view")).toHaveValue("street", { timeout: 12_000 });
      const map = page.locator(".leaflet-container");
      await map.click({ position: { x: 138, y: 142 } });
      const latitude = page.getByLabel("Latitude (optional)");
      const longitude = page.getByLabel("Longitude (optional)");
      await expect(latitude).toHaveValue(/^-?\d+\.\d+$/);
      await expect(longitude).toHaveValue(/^-?\d+\.\d+$/);
      const picked = { latitude: Number(await latitude.inputValue()), longitude: Number(await longitude.inputValue()) };
      const testVideo = {
        video_id: "test-video",
        title: "Reviewed test video",
        language: "en",
        summary: "Fixture used to verify loading the side-panel player.",
        watch_url: "https://www.youtube.com/watch?v=abcdefghijk",
        embed_url: "https://www.youtube-nocookie.com/embed/abcdefghijk?hl=en",
        source_url: "https://example.org",
      };
      await page.route("**/api/v1/companion/start", async (route) => {
        const response = await route.fetch();
        await route.fulfill({ response, json: { ...await response.json(), video: testVideo } });
      });
      await page.route("https://www.youtube-nocookie.com/embed/abcdefghijk?*", (route) =>
        route.fulfill({ contentType: "text/html", body: "<p>Test player loaded</p>" }),
      );
      const submission = page.waitForResponse((response) =>
        response.url().endsWith("/api/v1/incidents") && response.request().method() === "POST",
      );
      await page.getByRole("button", { name: "Confirm & Submit Emergency Report" }).click();
      const saved = await submission;
      expect(saved.status()).toBe(201);
      const { id } = await saved.json();
      expect(saved.request().postDataJSON()).toMatchObject({ ...picked, casualties_count: assistance });

      const companion = page.getByRole("dialog", { name: "TERA AI Emergency Companion" });
      const panel = companion.locator("aside");
      await expect(panel.getByText("People needing help")).toBeVisible();
      await expect(panel.getByText(String(assistance), { exact: true })).toBeVisible();
      await expect(panel.getByRole("heading", { name: "Road collision scene safety" })).toBeVisible();
      await expect(companion.getByText("I have opened your report.")).toBeVisible();
      await panel.getByRole("button", { name: "Play recommended video" }).click();
      await expect(panel.locator("iframe")).toHaveAttribute("src", /[?&]autoplay=1/);
      await expect(panel.frameLocator("iframe").getByText("Test player loaded")).toBeVisible();
      await companion.getByPlaceholder("Type an update or answer…").fill("There is smoke near the entrance.");
      await companion.getByRole("button", { name: "Send message" }).click();
      await expect(panel.getByText("Smoke reported")).toBeVisible();
      await companion.getByRole("button", { name: "End companion conversation" }).click();

      await page.goto("/login");
      await page.getByLabel("Email address").fill("operator@example.com");
      await page.getByLabel("Password", { exact: true }).fill("test-passphrase-123");
      await page.getByRole("button", { name: "Sign in", exact: true }).click();
      await expect(page).toHaveURL(/\/app(?:\/.*)?$/);
      const detail = await page.request.get(`/api/v1/incidents/${id}`);
      expect(detail.ok()).toBeTruthy();
      expect(await detail.json()).toMatchObject({ ...picked, casualties_count: assistance });
      const voice = await page.request.get(`/api/v1/incidents/${id}/voice`);
      expect(voice.ok()).toBeTruthy();
      const attached = await voice.json();
      expect(attached.transcript.original).toBe(recognized.transcript);
      expect(attached.recording.duration).toBeGreaterThan(5);
      expect(attached.extraction.assistance_needed).toBe(assistance);
    } finally {
      await browser.close();
    }
  });
}
