import { expect, test } from "@playwright/test";

test("registration continues to email verification and preserves the account email", async ({ page }) => {
  const email = "person@example.test";
  await page.route("**/api/v1/auth/register", (route) => route.fulfill({ status: 201, json: {
    message: "Account created. Check your email for the verification code.", verification_email_sent: true,
  } }));
  await page.route("**/api/v1/auth/otp/verify", (route) => {
    expect(route.request().postDataJSON()).toMatchObject({ email, purpose: "verify", code: "123456" });
    return route.fulfill({ json: { message: "Email verified and signed in" } });
  });
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    id: "test-citizen", role: "citizen", email, name: "Test Person", organization_id: null,
  } }));
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Test Person");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("synthetic-passphrase-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/verify$/);
  await expect(page.getByLabel("Email address")).toHaveValue(email);
  await page.getByLabel("Six-digit email code").fill("123456");
  await page.getByRole("button", { name: "Verify code" }).click();
  await expect(page).toHaveURL(/\/app\/citizen$/);
});

test("password recovery uses the direct forgot and reset routes", async ({ page }) => {
  const email = "person@example.test";
  await page.route("**/api/v1/auth/forgot-password", (route) => {
    expect(route.request().postDataJSON()).toEqual({ email });
    return route.fulfill({ json: { message: "If the account is eligible, a code has been sent." } });
  });
  await page.route("**/api/v1/auth/reset-password", (route) => {
    expect(route.request().postDataJSON()).toMatchObject({ email, code: "654321", password: "another-passphrase-123" });
    return route.fulfill({ json: { message: "Success" } });
  });
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page).toHaveURL(/\/forgot-password$/);
  await expect(page.getByRole("heading", { name: "Recover your account." })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await expect(page.getByLabel("Email address")).toHaveValue(email);
  await page.getByRole("button", { name: "Send email code" }).click();
  await expect(page).toHaveURL(/\/reset-password$/);
  await expect(page.getByLabel("Email address")).toHaveValue(email);
  await page.getByLabel("New password").fill("another-passphrase-123");
  await page.getByLabel("Six-digit email code").fill("654321");
  await page.getByRole("button", { name: "Reset password" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText("Password changed. Sign in with your new password.")).toBeVisible();
});
