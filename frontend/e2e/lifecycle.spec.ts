import { test, expect, Browser } from "@playwright/test";
const voiceFixture = process.env.TERA_E2E_LIFECYCLE_WAV;
const screenshotDirectory = process.env.TERA_LIFECYCLE_SCREENSHOTS;
if (voiceFixture) test.use({ launchOptions: { args: [
  "--use-fake-device-for-media-stream",
  "--use-fake-ui-for-media-stream",
  `--use-file-for-fake-audio-capture=${voiceFixture}%noloop`,
] } });

const password = "test-passphrase-123";
async function signIn(browser: Browser, role: string) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Email address").fill(role + "@example.com");
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app(?:\/.*)?$/);
  return { page, context };
}
test("citizen → operator → responder → hospital → closure survives portal reloads", async ({
  browser,
  page,
}) => {
  test.skip(
    !process.env.TERA_E2E_URL,
    "Requires explicitly seeded isolated E2E database",
  );
  test.setTimeout(120_000);
  if (screenshotDirectory) await page.setViewportSize({ width: 1440, height: 900 });
  const capture = async (target: typeof page, name: string) => {
    if (screenshotDirectory) await target.screenshot({ path: `${screenshotDirectory}/${name}.png` });
  };
  const landmark = `E2E East Gate ${Date.now()}`;
  if (voiceFixture) {
    await page.context().grantPermissions(["microphone"]);
    await page.goto("/report/voice");
    await expect(page.getByText("Server-based voice recognition ready")).toBeVisible();
    await page.getByLabel("Spoken language selector").selectOption("en");
    await page.getByRole("button", { name: "Start Recording" }).click();
    await expect(page.getByRole("button", { name: "Done", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Done", exact: true }).scrollIntoViewIfNeeded();
    await capture(page, "01-recording");
    await expect.poll(async () => Number((await page.locator(".live-timer").textContent())?.split(":").at(-1)), {
      timeout: 20_000,
    }).toBeGreaterThanOrEqual(12);
    const transcription = page.waitForResponse((response) => response.url().endsWith("/api/v1/voice/transcribe"));
    await page.getByRole("button", { name: "Done", exact: true }).click();
    const response = await transcription;
    expect(response.status()).toBe(200);
    const result = await response.json();
    expect(result.provider).toBe("local-whisper");
    expect(result.transcript).toMatch(/Maple Bridge/i);
    await expect(page.locator(".transcript-textarea")).toHaveValue(result.transcript);
    await page.getByPlaceholder("e.g. Near Bus Stand, Tirupati").fill(landmark);
    await page.getByLabel("Latitude (optional)").fill("13.630000");
    await page.getByLabel("Longitude (optional)").fill("79.410000");
    await capture(page, "02-extraction-and-pin");
    await page.getByRole("button", { name: "Confirm & Submit Emergency Report" }).click();
    await expect(page.getByRole("heading", { name: "Emergency Report Submitted Successfully" })).toBeVisible();
    await capture(page, "03-case-and-tracking-receipt");
    const pdfLink = page.getByRole("link", { name: "Download incident report PDF" });
    const download = page.waitForEvent("download");
    await pdfLink.click();
    const document = await download;
    if (screenshotDirectory) await document.saveAs(`${screenshotDirectory}/case-report.pdf`);
    expect(document.suggestedFilename()).toMatch(/-report\.pdf$/);
    await page.getByRole("button", { name: "Save to My cases on this device" }).click();
    await expect(page.getByRole("link", { name: "My cases", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Launch AI First-Aid Companion" }).click();
    await expect(page.getByRole("dialog").getByText(landmark, { exact: true })).toBeVisible();
    await capture(page, "04-companion");
    await page.getByRole("button", { name: "End companion conversation" }).click();
  } else {
    await page.goto("/report");
    await page.getByLabel("What is happening?").fill("E2E lifecycle incident for isolated acceptance verification");
    await page.getByLabel("Address or nearby landmark").fill(landmark);
    await page.getByText("Add directions for the ambulance").click();
    await page.getByLabel("Building, floor or room").fill("Second floor");
    await page.getByLabel("Gate, entrance or pickup point").fill("West gate");
    await page.getByRole("button", { name: "Submit emergency report" }).click();
  }
  await page.getByRole("link", { name: "Track My Incident Status", exact: true }).click();
  await expect(page).toHaveURL(/\/track\/TRK-/);
  const tracking = page.url();
  await expect(page.getByText("Report saved · Awaiting operator review", { exact: true })).toBeVisible();
  const operator = await signIn(browser, "operator"),
    responder = await signIn(browser, "responder"),
    hospital = await signIn(browser, "hospital"),
    supervisor = await signIn(browser, "admin");
  try {
    await operator.page.getByRole("button", { name: /Incident Register/ }).click();
    const row = operator.page
      .getByRole("row")
      .filter({ hasText: landmark })
      .first();
    await row.getByRole("link").first().click();
    const incident = operator.page.url();
    if (voiceFixture) {
      const id = new URL(incident).pathname.split("/").at(-1);
      const detail = await operator.page.request.get(`/api/v1/incidents/${id}`);
      expect(await detail.json()).toMatchObject({ latitude: 13.63, longitude: 79.41 });
      const voice = await operator.page.request.get(`/api/v1/incidents/${id}/voice`);
      expect((await voice.json()).transcript.original).toMatch(/Maple Bridge/i);
      await capture(operator.page, "05-operator-received-report");
    } else {
      await expect(operator.page.getByText(/Gate or pickup point: West gate/).first()).toBeVisible();
    }
    const ownerPanel = (target: typeof page) => target.locator("section.panel").filter({ has: target.getByRole("heading", { name: "Dispatch ownership" }) });
    await operator.page.getByRole("button", { name: "Acknowledge and take ownership" }).click();
    await expect(ownerPanel(operator.page).getByText("E2E operator", { exact: true })).toBeVisible();
    await operator.page.getByLabel("Handoff recipient").selectOption({ label: "E2E admin" });
    await operator.page.getByRole("button", { name: "Request handoff" }).click();
    await expect(operator.page.getByText(/The current owner stays responsible/)).toBeVisible();
    await supervisor.page.goto(incident);
    await supervisor.page.getByRole("button", { name: "Accept case handoff" }).click();
    await expect(ownerPanel(supervisor.page).getByText("E2E admin", { exact: true })).toBeVisible();
    await supervisor.page.getByText("Record a fallback contact", { exact: true }).click();
    await supervisor.page.getByLabel("Who you contacted").selectOption("supervisor");
    await supervisor.page.getByLabel("Outcome", { exact: true }).fill("Synthetic dispatch fallback recorded.");
    await supervisor.page.getByRole("button", { name: "Save contact outcome" }).click();
    await expect(supervisor.page.getByText("Synthetic dispatch fallback recorded.", { exact: true })).toBeVisible();
    await capture(supervisor.page, "05a-dispatch-ownership-and-fallback");
    await operator.page.getByLabel("Assessed priority").selectOption("high");
    await operator.page
      .getByLabel("Verification notes")
      .fill("E2E verified by control");
    await operator.page
      .getByRole("button", { name: "Verify incident" })
      .click();
    if (voiceFixture) {
      await operator.page.getByRole("button", { name: "Open police handoff" }).click();
      await operator.page.getByLabel("Police recipient").selectOption({ label: "Emergency control room by phone" });
      await operator.page.getByLabel("Verified details to share with police").fill("Synthetic drill for jurisdiction and scene coordination.");
      await operator.page.getByRole("button", { name: "Prepare police handoff" }).click();
      await operator.page.getByLabel("Police acknowledgement reference or contact name").fill("DRILL-POLICE-001");
      await operator.page.getByRole("button", { name: "Record police acknowledgement" }).click();
      await expect(operator.page.getByText("Police acknowledgement recorded: DRILL-POLICE-001")).toBeVisible();
      await capture(operator.page, "05b-police-handoff");
    }
    await operator.page.getByRole("button", { name: "Add Casualty" }).click();
    await operator.page.getByPlaceholder("Patient Name / Identifier (e.g. Casualty 2)").fill("E2E patient");
    await operator.page.getByRole("button", { name: "Save Casualty" }).click();
    await operator.page.getByRole("checkbox", { name: "E2E patient" }).check();
    await operator.page
      .getByLabel("Available ambulance")
      .selectOption({ label: "E2E-001 (Advanced Life Support (ALS))" });
    await operator.page
      .getByLabel("Available responder")
      .selectOption({ label: "E2E responder" });
    await operator.page.getByRole("button", { name: "Dispatch team" }).click();
    await expect(page.getByText("Crew assigned · Awaiting crew acceptance", { exact: true })).toBeVisible();
    await responder.page.getByRole("link", { name: "Field missions" }).click();
    const acknowledge = responder.page.getByRole("button", { name: "Confirm acknowledged", exact: true });
    await expect(acknowledge).toBeVisible();
    await responder.context.setOffline(true);
    await acknowledge.click();
    await expect(responder.page.getByRole("status").filter({ hasText: "acknowledged is pending" })).toBeVisible();
    await responder.context.setOffline(false);
    await expect(responder.page.getByRole("button", { name: "Confirm en route", exact: true })).toBeVisible();
    await responder.page.getByRole("button", { name: "Confirm en route", exact: true }).click();
    await expect(responder.page.getByRole("button", { name: "Confirm on scene", exact: true })).toBeVisible();
    if (voiceFixture) {
      await responder.context.grantPermissions(["geolocation"]);
      const responderFix = { latitude: 13.6215, longitude: 79.4025, accuracy: 8 };
      await responder.context.setGeolocation(responderFix);
      await responder.page.getByRole("button", { name: "One-Time Fix" }).click();
      const trackEndpoint = `/api/v1/public/track/${new URL(tracking).pathname.split("/").at(-1)}`;
      await expect.poll(async () => (await (await page.request.get(trackEndpoint)).json()).ambulance_location?.latitude).toBe(responderFix.latitude);
      await responder.context.setGeolocation({ ...responderFix, latitude: 13.625, longitude: 79.405 });
      await responder.page.getByRole("button", { name: "One-Time Fix" }).click();
      await expect.poll(async () => (await (await page.request.get(trackEndpoint)).json()).ambulance_location?.latitude).toBe(13.625);
      await page.reload();
      await expect(page.getByText("Assigned Emergency Ambulance")).toBeVisible();
      const mapTitle = page.getByText("Ambulance location", { exact: true });
      await mapTitle.evaluate((element) => element.scrollIntoView({ block: "start" }));
      const mapSelector = page.getByRole("combobox", { name: "Map view", exact: true });
      await expect(mapSelector).toBeVisible({ timeout: 15000 });
      await mapTitle.evaluate((element) => element.scrollIntoView({ block: "start" }));
      await expect(mapSelector).toBeInViewport();
      expect(await mapSelector.evaluate((selector) => {
        const container = selector.closest(".tera-map-container")?.parentElement;
        return !!container && selector.getBoundingClientRect().bottom <= container.getBoundingClientRect().bottom;
      })).toBe(true);
      await capture(page, "06-citizen-live-tracking");
      await capture(responder.page, "07-field-responder");
    }
    await responder.page.getByRole("button", { name: "Confirm on scene", exact: true }).click();
    await expect(responder.page.getByRole("button", { name: "Confirm on scene", exact: true })).toHaveCount(0);
    await operator.page.getByRole("button", { name: /Assign Hospital/ }).first().click();
    await operator.page.getByText("E2E hospital", { exact: true }).click();
    await operator.page.getByRole("button", { name: "Confirm Referral to E2E hospital" }).click();
    await hospital.page.getByRole("link", { name: "Hospital network" }).click();
    await hospital.page.getByRole("button", { name: /Accept & Reserve Bed/ }).click();
    await hospital.page.getByRole("button", { name: /Incoming Referrals/ }).click();
    await expect(hospital.page.getByText("accepted", { exact: true })).toBeVisible();
    await capture(hospital.page, "08-hospital-bed-reserved");
    if (voiceFixture) {
      await page.reload();
      await expect(page.getByText("E2E hospital", { exact: true }).first()).toBeVisible();
      await page.getByText("Hospital coordination", { exact: true }).scrollIntoViewIfNeeded();
      await capture(page, "09-citizen-hospital-destination");
    }
    for (const next of ["transporting", "handover"]) {
      await responder.page
        .getByRole("button", { name: "Confirm " + next, exact: true })
        .click();
      await expect(
        responder.page.getByRole("button", {
          name: "Confirm " + next,
          exact: true,
        }),
      ).toHaveCount(0);
    }
    await hospital.page.getByRole("button", { name: /Patient Arrivals/ }).click();
    const arrival = hospital.page.locator('.referral-card-v2').filter({has: hospital.page.locator(`a[href="${new URL(incident).pathname}"]`)});
    const confirmArrival = arrival.getByRole("button", { name: "Confirm Patient Arrival at ER" });
    await confirmArrival.click();
    await expect(confirmArrival).toHaveCount(0);
    await arrival.getByRole("button", { name: "Complete Bed Handover" }).click();
    await expect(arrival).toHaveCount(0);
    await responder.page
      .getByRole("button", { name: "Confirm completed", exact: true })
      .click();
    await expect(
      responder.page.locator("section.panel").filter({has: responder.page.locator(`a[href="${new URL(incident).pathname}"]`)}).getByText("completed", { exact: true }),
    ).toBeVisible();
    await operator.page.goto(incident);
    await operator.page
      .getByLabel("Closure summary")
      .fill("E2E hospital handover and mission completion confirmed");
    await operator.page.getByRole("button", { name: "Close incident" }).click();
    await expect(
      operator.page.getByText("closed", { exact: true }),
    ).toBeVisible();
    for (const p of [operator.page, responder.page, hospital.page]) {
      await p.reload();
      await expect(p.getByRole("alert")).toHaveCount(0);
    }
    await page.goto(tracking);
    await expect(page.getByText("closed", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByText("closed", { exact: true })).toBeVisible();
    await page.getByText("closed", { exact: true }).scrollIntoViewIfNeeded();
    await capture(page, "10-case-closed");
    if (voiceFixture) {
      await page.goto("/track");
      await expect(page.getByRole("heading", { name: "My cases on this device" })).toBeVisible();
      await capture(page, "11-my-cases");
      await page.locator(`#my-cases a[href="${new URL(tracking).pathname}"]`).click();
      await expect(page.getByText("closed", { exact: true })).toBeVisible();
    }
  } finally {
    await responder.context.setOffline(false);
    await operator.context.close();
    await responder.context.close();
    await hospital.context.close();
    await supervisor.context.close();
  }
});

test("two crews hand over their own patients at different hospitals", async ({ browser, page }) => {
  test.skip(process.env.TERA_E2E_MULTI_UNIT !== "1", "Requires optional multi-unit seed fixtures");
  test.setTimeout(120_000);
  const landmark = `E2E two-unit drill ${Date.now()}`;
  await page.goto("/report/manual");
  await page.getByLabel("What is happening?").fill("Two casualties require separate ambulance transport");
  await page.getByLabel("Address or nearby landmark").fill(landmark);
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  const tracking = page.getByRole("link", { name: "Track My Incident Status", exact: true });
  await expect(tracking).toBeVisible();
  const trackingPath = (await tracking.getAttribute("href"))!;

  const operator = await signIn(browser, "operator");
  const first = await signIn(browser, "responder");
  const second = await signIn(browser, "responder2");
  const receiving = await signIn(browser, "hospital");
  const alternate = await signIn(browser, "hospital2");
  const dispatch = operator.page;
  const assignments = [
    { patient: "E2E patient North", unit: "E2E-001", crew: "E2E responder", facility: "E2E hospital", responder: first.page, hospital: receiving.page },
    { patient: "E2E patient South", unit: "E2E-002", crew: "E2E second responder", facility: "E2E second hospital", responder: second.page, hospital: alternate.page },
  ];
  try {
    await dispatch.getByRole("button", { name: /Incident Register/ }).click();
    await dispatch.getByRole("row").filter({ hasText: landmark }).getByRole("link", { name: /medical/ }).click();
    const incident = dispatch.url();
    await dispatch.getByLabel("Assessed priority").selectOption("high");
    await dispatch.getByLabel("Verification notes").fill("Two independent transfers verified");
    await dispatch.getByRole("button", { name: "Verify incident" }).click();

    for (const { patient } of assignments) {
      await dispatch.getByRole("button", { name: "Add Casualty" }).click();
      await dispatch.getByPlaceholder("Patient Name / Identifier (e.g. Casualty 2)").fill(patient);
      await dispatch.getByRole("button", { name: "Save Casualty" }).click();
      await expect(dispatch.getByRole("checkbox", { name: patient })).toBeVisible();
    }
    for (const { patient, unit, crew } of assignments) {
      await dispatch.getByRole("checkbox", { name: patient }).check();
      await dispatch.getByLabel("Available ambulance").selectOption({ label: `${unit} (Advanced Life Support (ALS))` });
      await dispatch.getByLabel("Available responder").selectOption({ label: crew });
      await dispatch.getByRole("button", { name: "Dispatch team" }).click();
      await expect(dispatch.getByRole("group", { name: `Active unit ${unit}` })).toBeVisible();
      await expect(dispatch.getByRole("checkbox", { name: patient })).toHaveCount(0);
    }

    for (const { patient, facility } of assignments) {
      const casualty = dispatch.getByRole("group", { name: patient });
      await casualty.getByRole("button", { name: /Assign Hospital/ }).click();
      await dispatch.getByText(facility, { exact: true }).click();
      await dispatch.getByRole("button", { name: `Confirm Referral to ${facility}` }).click();
      await expect(dispatch.getByRole("button", { name: `Confirm Referral to ${facility}` })).toHaveCount(0);
    }

    const incidentPath = `/api/v1/incidents/${new URL(incident).pathname.split("/").at(-1)}`;
    const dispatchDetail = await dispatch.request.get(incidentPath);
    expect(dispatchDetail.ok()).toBeTruthy();
    const activeMissions: { id: string; ambulance_registration: string }[] = (await dispatchDetail.json()).active_missions;
    for (const [index, { patient, unit, responder, hospital, facility }] of assignments.entries()) {
      const other = assignments[1 - index];
      for (const portal of [responder, hospital]) {
        const patients = await portal.request.get(`${incidentPath}/patients`);
        expect(patients.ok()).toBeTruthy();
        expect((await patients.json()).map((row: { name: string }) => row.name)).toEqual([patient]);
        const triage = await portal.request.get(`${incidentPath}/triage`);
        expect(triage.ok()).toBeTruthy();
        expect((await triage.json()).patients.map((row: { name: string }) => row.name)).toEqual([patient]);
        const result = await portal.request.get(incidentPath);
        expect(result.ok()).toBeTruthy();
        const detail = await result.json();
        expect(detail.referral.hospital_name).toBe(facility);
        expect(JSON.stringify(detail.events)).toContain(patient);
        expect(JSON.stringify(detail.events)).not.toContain(other.patient);
        if (portal === responder) {
          expect(detail.mission.ambulance_registration).toBe(unit);
        } else {
          expect(detail.mission).toBeNull();
        }
        const referrals = await portal.request.get("/api/v1/referrals");
        expect(referrals.ok()).toBeTruthy();
        const incidentId = incidentPath.split("/").at(-1);
        const ownReferrals = (await referrals.json()).filter((row: { incident_id: string }) => row.incident_id === incidentId);
        expect(ownReferrals.map((row: { patient_name: string }) => row.patient_name)).toEqual([patient]);
        const notifications = await portal.request.get("/api/v1/notifications");
        expect(notifications.ok()).toBeTruthy();
        const ownEvents = (await notifications.json()).filter((row: { incident_id: string }) => row.incident_id === incidentId);
        expect(JSON.stringify(ownEvents)).toContain(patient);
        expect(JSON.stringify(ownEvents)).not.toContain(other.patient);
        const assignmentEvents = ownEvents.filter((event: { kind: string }) => event.kind === "mission.assigned");
        expect(assignmentEvents.map((event: { payload: { mission_id: string } }) => event.payload.mission_id)).toEqual(
          activeMissions.filter((mission) => mission.ambulance_registration === unit).map((mission) => mission.id),
        );
      }
      await responder.getByRole("link", { name: "Field missions" }).click();
      for (const status of ["acknowledged", "en route", "on scene"]) {
        const advance = responder.getByRole("button", { name: `Confirm ${status}`, exact: true });
        await expect(advance).toHaveCount(1);
        await advance.click();
        await expect(advance).toHaveCount(0);
      }
      await hospital.getByRole("link", { name: "Hospital network" }).click();
      await expect(hospital.getByText(patient, { exact: true })).toBeVisible();
      await expect(hospital.getByText(assignments[1 - index].patient, { exact: true })).toHaveCount(0);
      await hospital.getByRole("button", { name: /Accept & Reserve Bed/ }).click();
      for (const status of ["transporting", "handover"]) {
        const advance = responder.getByRole("button", { name: `Confirm ${status}`, exact: true });
        await advance.click();
        await expect(advance).toHaveCount(0);
      }
      await hospital.getByRole("button", { name: /Patient Arrivals/ }).click();
      const arrival = hospital.locator(".referral-card-v2").filter({ hasText: patient });
      const confirmArrival = arrival.getByRole("button", { name: "Confirm Patient Arrival at ER" });
      await confirmArrival.click();
      await expect(confirmArrival).toHaveCount(0);
      await arrival.getByRole("button", { name: "Complete Bed Handover" }).click();
      await expect(arrival).toHaveCount(0);
      await responder.getByRole("button", { name: "Confirm completed", exact: true }).click();
      const mission = responder.locator("section.panel").filter({
        has: responder.locator(`a[href="${new URL(incident).pathname}"]`),
      });
      await expect(mission.getByText("completed", { exact: true })).toBeVisible();
      if (index === 0) {
        await expect(dispatch.getByRole("group", { name: `Active unit ${assignments[1].unit}` })).toBeVisible();
        await expect(dispatch.getByRole("button", { name: "Close incident" })).toHaveCount(0);
      }
    }
    await dispatch.goto(incident);
    await dispatch.getByLabel("Closure summary").fill("Both independent handovers and mission outcomes confirmed");
    await dispatch.getByRole("button", { name: "Close incident" }).click();
    await expect(dispatch.getByText("closed", { exact: true })).toBeVisible();
    await page.goto(trackingPath);
    await expect(page.getByText("closed", { exact: true })).toBeVisible();
  } finally {
    await Promise.all([operator, first, second, receiving, alternate].map(({ context }) => context.close()));
  }
});

test("voice auto-submits exactly once after consent and a confirmed GPS pin", async ({ page }) => {
  test.skip(!voiceFixture, "Requires a real synthetic microphone recording");
  test.setTimeout(80_000);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.context().grantPermissions(["microphone", "geolocation"]);
  await page.context().setGeolocation({ latitude: 13.6321, longitude: 79.4123, accuracy: 8 });
  await page.route("https://nominatim.openstreetmap.org/**", (route) => route.abort());
  await page.goto("/report/voice");
  await page.getByRole("button", { name: "Find my GPS position" }).click();
  await page.getByRole("button", { name: "Use GPS as emergency location" }).click();
  await page.getByRole("checkbox", { name: "Submit after transcription using this exact location" }).check();
  await page.getByRole("button", { name: "Start Recording" }).click();
  await expect.poll(async () => Number((await page.locator(".live-timer").textContent())?.split(":").at(-1)), {
    timeout: 20_000,
  }).toBeGreaterThanOrEqual(12);
  const timedReports: unknown[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/api/v1/incidents") && request.method() === "POST") timedReports.push(request.postDataJSON());
  });
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Emergency Report Submitted Successfully" })).toBeVisible({ timeout: 30000 });
  expect(timedReports).toEqual([expect.objectContaining({ latitude: 13.6321, longitude: 79.4123, recording_id: expect.any(String) })]);
});

test("dispatch confirms and closes an outside response with an auditable partner handoff", async ({ browser, page }) => {
  test.skip(!process.env.TERA_E2E_URL, "Requires explicitly seeded isolated E2E database");
  const landmark = `Synthetic mutual aid gate ${Date.now()}`;
  await page.goto("/report");
  await page.getByLabel("What is happening?").fill("Synthetic request for outside ambulance coordination");
  await page.getByLabel("Address or nearby landmark").fill(landmark);
  await page.getByRole("button", { name: "Submit emergency report" }).click();
  await page.getByRole("link", { name: "Track My Incident Status", exact: true }).click();
  const operator = await signIn(browser, "operator");
  try {
    await operator.page.getByRole("button", { name: /Incident Register/ }).click();
    await operator.page.getByRole("row").filter({ hasText: landmark }).getByRole("link").first().click();
    await operator.page.getByRole("button", { name: "Acknowledge and take ownership" }).click();
    await operator.page.getByText("Record a partner request", { exact: true }).click();
    await operator.page.getByLabel("Partner desk").fill("Synthetic mutual aid desk");
    await operator.page.getByLabel("External contact channel").selectOption("radio");
    await operator.page.getByLabel("Assistance requested").fill("Requested an alternate ambulance for this synthetic drill.");
    await operator.page.getByRole("button", { name: "Save request record" }).click();
    await expect(operator.page.getByText("Awaiting partner confirmation", { exact: true })).toBeVisible();
    await operator.page.getByLabel("Partner response").selectOption("accepted");
    await operator.page.getByLabel("Partner reference or duty staff name").fill("DRILL-ACCEPTED");
    await operator.page.getByLabel("Confirmed outcome or follow-up").fill("Synthetic desk confirmed the response.");
    await operator.page.getByRole("button", { name: "Save partner response" }).click();
    await expect(operator.page.getByText("Partner accepted the request", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByText("An outside response desk accepted the request", { exact: true })).toBeVisible();
    await expect(page.getByText("DRILL-ACCEPTED")).toHaveCount(0);
    await operator.page.getByLabel("Partner response").selectOption("completed");
    await operator.page.getByLabel("Partner reference or duty staff name").fill("DRILL-CONCLUDED");
    await operator.page.getByLabel("Confirmed outcome or follow-up").fill("Synthetic partner confirmed the outcome.");
    await operator.page.getByRole("button", { name: "Save partner response" }).click();
    await expect(operator.page.getByText("External outcome confirmed", { exact: true })).toBeVisible();
    await operator.page.reload();
    await operator.page.getByLabel("Closure summary").fill("Synthetic outside response confirmed and closed");
    await operator.page.getByRole("button", { name: "Close incident" }).click();
    await expect(operator.page.getByText("This incident is finalized. Its history remains available.")).toBeVisible();
    await page.reload();
    await expect(page.getByRole("status").filter({ hasText: /^Incident closed$/ })).toBeVisible();
  } finally {
    await operator.context.close();
  }
});
