import { expect, test } from "@playwright/test";

test("coverage follows the emergency category selected by the reporter", async ({ page }) => {
  await page.route("**/api/v1/public/coverage?*", (route) => {
    const category = new URL(route.request().url()).searchParams.get("category");
    return route.fulfill({ json: {
      covered: category === "medical", organizations: category === "medical" ? ["Synthetic medical team"] : [],
    } });
  });
  await page.goto("/report/manual");
  await page.getByLabel("Latitude (optional)").fill("13.63");
  await page.getByLabel("Longitude (optional)").fill("79.41");
  await expect(page.getByText(/Scheduled pilot coverage: Synthetic medical team/)).toBeVisible();
  await page.getByLabel("Emergency Category").selectOption("fire");
  await expect(page.getByText(/No staffed pilot coverage was found for this pin and emergency type/)).toBeVisible();
  await expect(page.getByText(/Scheduled pilot coverage: Synthetic medical team/)).toHaveCount(0);
});

test("administrators can add an overnight recurring staffed shift", async ({ page }) => {
  const organization = "fixture-org";
  let saved: Record<string, unknown> | undefined;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-admin", name: "Admin Fixture", email: "admin@example.test", role: "admin", organization_id: organization,
  } }));
  await page.route(/\/api\/v1\/organizations(?:\?|$)/, (route) => route.fulfill({ json: [{ id: organization, name: "Synthetic organization" }] }));
  await page.route("**/api/v1/organizations/" + organization + "/pilot-area", (route) => {
    if (route.request().method() === "PUT") {
      saved = route.request().postDataJSON();
      return route.fulfill({ json: saved });
    }
    return route.fulfill({ json: saved ?? {
      latitude: 13.63, longitude: 79.41, radius_km: 10, active: true, approval_reference: "Synthetic approval",
      staffed_from: "2026-12-20T00:00:00Z", staffed_until: "2026-12-28T00:00:00Z", supported_categories: ["medical"],
    } });
  });
  await page.goto("/app/resources");
  await page.getByLabel("Control organization").selectOption(organization);
  await page.getByRole("button", { name: "Add weekly shift" }).click();
  await page.getByLabel("Shift day").selectOption("6");
  await page.getByLabel("Shift starts").fill("22:00");
  await page.getByLabel("Shift ends").fill("06:00");
  await page.getByRole("button", { name: "Save staffed coverage" }).click();
  await expect.poll(() => saved).toMatchObject({
    staffing_timezone: "Asia/Kolkata", weekly_staffing: [{ weekday: 6, start: "22:00", end: "06:00" }],
  });
});

test("administrators can approve a reviewed pilot configuration and suspend it", async ({ page }) => {
  const organization = "fixture-org";
  let approval: Record<string, unknown> | null = null;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-admin", name: "Admin Fixture", email: "admin@example.test", role: "admin", organization_id: organization,
  } }));
  await page.route(/\/api\/v1\/organizations(?:\?|$)/, (route) => route.fulfill({ json: [{ id: organization, name: "Synthetic organization" }] }));
  await page.route("**/api/v1/organizations/" + organization + "/pilot-area", (route) => route.fulfill({ json: {
    latitude: 13.63, longitude: 79.41, radius_km: 10, active: true, approval_reference: "Synthetic reference",
    staffed_from: "2026-12-20T00:00:00Z", staffed_until: "2026-12-28T00:00:00Z",
    supported_categories: ["medical"], approval_revision: 3,
  } }));
  const path = "**/api/v1/organizations/" + organization + "/pilot-approval";
  await page.route(path, (route) => {
    if (route.request().method() === "PUT") {
      const request = route.request().postDataJSON();
      expect(request.approval_revision).toBe(3);
      approval = { ...request, status: "approved" };
    }
    return route.fulfill({ json: approval });
  });
  await page.route(path + "/suspend", (route) => {
    approval = { ...approval, status: "suspended", suspension_reason: route.request().postDataJSON().reason };
    return route.fulfill({ json: approval });
  });
  await page.goto("/app/resources");
  await page.getByLabel("Control organization").selectOption(organization);
  await expect(page.getByText("Awaiting operating approval")).toBeVisible();
  await page.getByLabel("Approved operating policy reference").fill("Synthetic policy");
  await page.getByLabel("Documented readiness").fill("Completed synthetic readiness drill");
  await page.getByLabel("Escalation contact").fill("Fixture supervisor");
  await page.getByLabel("Emergency fallback procedure").fill("Use existing synthetic fallback");
  await page.getByRole("button", { name: "Approve pilot operation" }).click();
  await page.getByLabel("Suspension reason").fill("Synthetic pause");
  await page.getByRole("button", { name: "Suspend pilot operation" }).click();
  await expect(page.getByText("Synthetic pause", { exact: true })).toBeVisible();
});

test("administrators can choose the pilot's receiving hospitals", async ({ page }) => {
  const organization = "fixture-org";
  let selected: Record<string, unknown> | undefined;
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "fixture-admin", name: "Admin Fixture", email: "admin@example.test", role: "admin", organization_id: organization,
  } }));
  await page.route(/\/api\/v1\/organizations(?:\?|$)/, (route) => route.fulfill({ json: [{ id: organization, name: "Synthetic organization" }] }));
  await page.route(/\/api\/v1\/hospitals\?/, (route) => route.fulfill({ json: [
    { id: "approved-hospital", name: "Partner hospital", verification_status: "Approved", operating_status: "Operational" },
    { id: "unapproved-hospital", name: "Unapproved hospital", verification_status: "Submitted", operating_status: "Operational" },
  ] }));
  await page.route("**/api/v1/organizations/" + organization + "/pilot-area", (route) => route.fulfill({ json: {
    latitude: 13.63, longitude: 79.41, radius_km: 10, active: true, approval_reference: "Synthetic reference",
    staffed_from: "2026-12-20T00:00:00Z", staffed_until: "2026-12-28T00:00:00Z",
    supported_categories: ["medical"], approval_revision: 3,
  } }));
  await page.route("**/api/v1/organizations/" + organization + "/pilot-hospitals", (route) => {
    if (route.request().method() === "PUT") selected = route.request().postDataJSON();
    return route.fulfill({ json: { hospital_ids: selected?.hospital_ids ?? [], approval_revision: selected ? 4 : 3 } });
  });
  await page.route("**/api/v1/organizations/" + organization + "/pilot-approval", (route) => route.fulfill({ json: null }));
  await page.goto("/app/resources");
  await page.getByLabel("Control organization").selectOption(organization);
  const hospitals = page.getByLabel("Receiving hospitals (select all that apply)");
  await expect(hospitals.getByRole("option", { name: /Unapproved hospital/ })).toHaveCount(0);
  await hospitals.selectOption("approved-hospital");
  await page.getByRole("button", { name: "Save receiving hospitals" }).click();
  await expect.poll(() => selected).toEqual({ hospital_ids: ["approved-hospital"], approval_revision: 3 });
});
