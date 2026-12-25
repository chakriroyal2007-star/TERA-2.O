import { expect, test } from "@playwright/test";

test("a citizen can find saved cases and edit their own profile", async ({ page }) => {
  const account = {
    id: "citizen-fixture", email: "person@example.test", name: "Test Reporter",
    role: "citizen", organization_id: null, verified: true, phone: null,
  };
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: account }));
  await page.route("**/api/v1/auth/profile", (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: account });
    expect(route.request().postDataJSON()).toEqual({ name: "Updated Reporter", phone: "+91 12345 67890" });
    return route.fulfill({ json: { ...account, name: "Updated Reporter", phone: "+91 12345 67890" } });
  });
  await page.route("**/api/v1/account/tracking", (route) => route.fulfill({ json: [
    { case_id: "TERA-FIXTURE-SAVED", created_at: "2026-01-01T12:00:00Z" },
  ] }));
  await page.goto("/app");
  await expect(page).toHaveURL(/\/app\/citizen$/);
  await page.getByRole("link", { name: "Find saved cases" }).click();
  await expect(page.getByLabel("Choose a recent saved case")).toContainText("TERA-FIXTURE-SAVED");
  await page.getByRole("link", { name: "Profile", exact: true }).click();
  await expect(page.getByLabel("Email address")).toHaveValue(account.email);
  await page.getByLabel("Full name").fill("Updated Reporter");
  await page.getByLabel("Phone number (optional)").fill("+91 12345 67890");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
});

test("the citizen can save contacts and must consent before storing self-reported health details", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "citizen-fixture", email: "person@example.test", name: "Test Reporter",
    role: "citizen", organization_id: null, verified: true,
  } }));
  await page.route("**/api/v1/auth/emergency-profile", (route) => route.fulfill({ json: { contacts: [], health: null } }));
  await page.route("**/api/v1/auth/emergency-profile/contacts", (route) => {
    expect(route.request().postDataJSON().contacts[0]).toMatchObject({ name: "Synthetic contact", phone: "+911234567890" });
    return route.fulfill({ json: route.request().postDataJSON() });
  });
  await page.route("**/api/v1/auth/emergency-profile/health", (route) => {
    if (route.request().method() === "DELETE") return route.fulfill({ json: { health: null } });
    const body = route.request().postDataJSON();
    expect(body).toMatchObject({ allergies: "Synthetic allergy", consent_to_store: true });
    return route.fulfill({ json: { health: { ...body, source: "self_reported" } } });
  });
  await page.goto("/app/citizen/emergency-contacts");
  await page.getByRole("button", { name: "Add contact" }).click();
  await page.getByLabel("Contact name").fill("Synthetic contact");
  await page.getByLabel("Contact phone").fill("+91 12345 67890");
  await page.getByRole("button", { name: "Save contacts" }).click();
  await expect(page.getByText("Contacts saved.")).toBeVisible();

  await page.goto("/app/citizen/health-profile");
  const save = page.getByRole("button", { name: "Save health profile" });
  await page.getByLabel("Allergies (optional)").fill("Synthetic allergy");
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox", { name: /I agree to store/ }).check();
  await save.click();
  await expect(page.getByText("Self-reported health profile saved.")).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Remove health profile" }).click();
  await expect(page.getByText("Health profile removed.")).toBeVisible();
  await expect(page.getByLabel("Allergies (optional)")).toBeEmpty();
});

test("a reporter explicitly shares selected contacts for a saved case and can withdraw them", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "citizen-fixture", email: "person@example.test", name: "Test Reporter",
    role: "citizen", organization_id: null, verified: true,
  } }));
  await page.route("**/api/v1/account/tracking", (route) => route.fulfill({ json: [
    { case_id: "TERA-FIXTURE-SAVED", created_at: "2026-01-01T12:00:00Z" },
  ] }));
  const contact = { name: "Synthetic contact", phone: "+911234567890", relationship: "" };
  let shared: { contacts: typeof contact[]; shared_at: string } | null = null;
  await page.route("**/api/v1/account/tracking/TERA-FIXTURE-SAVED/emergency-contacts", (route) => {
    const method = route.request().method();
    if (method === "PUT") {
      expect(route.request().postDataJSON()).toEqual({ contacts: [[contact.name, contact.phone]], consent_to_share: true });
      shared = { contacts: [contact], shared_at: "2026-01-01T12:00:00Z" };
      return route.fulfill({ json: shared });
    }
    if (method === "DELETE") {
      shared = null;
      return route.fulfill({ json: { shared } });
    }
    return route.fulfill({ json: { available: [contact], shared, can_share: true } });
  });
  await page.goto("/app/citizen/incidents");
  await page.getByLabel("Choose a recent saved case").selectOption("TERA-FIXTURE-SAVED");
  await page.getByRole("link", { name: "Share emergency contacts for this case" }).click();
  const submit = page.getByRole("button", { name: "Share selected contacts" });
  await page.getByRole("checkbox", { name: /Synthetic contact/ }).check();
  await expect(submit).toBeDisabled();
  await page.getByRole("checkbox", { name: /I agree to share/ }).check();
  await submit.click();
  await expect(page.getByText("Currently shared")).toBeVisible();
  await page.getByRole("button", { name: "Withdraw shared contacts" }).click();
  await expect(page.getByText("Contact sharing withdrawn.")).toBeVisible();
  await expect(page.getByText("Currently shared")).toHaveCount(0);
});
