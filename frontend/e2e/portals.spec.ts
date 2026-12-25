import { test, expect } from "@playwright/test";
const home: Record<string, string> = {
  admin: "/app", operator: "/app", responder: "/app/missions",
  hospital: "/app/hospitals", analyst: "/app/analytics", citizen: "/app/citizen",
};
const pages: Record<string, string[]> = {
  admin: [
    "/app",
    "/app/missions",
    "/app/hospitals",
    "/app/analytics",
    "/app/resources",
    "/app/users",
    "/app/audit",
    "/app/complaints",
    "/app/system",
    "/app/account",
  ],
  operator: [
    "/app",
    "/app/missions",
    "/app/hospitals",
    "/app/analytics",
    "/app/account",
  ],
  responder: ["/app", "/app/incidents", "/app/missions", "/app/account"],
  hospital: ["/app", "/app/incidents", "/app/hospitals", "/app/account"],
  analyst: [
    "/app",
    "/app/missions",
    "/app/hospitals",
    "/app/analytics",
    "/app/account",
  ],
  citizen: ["/app", "/app/citizen/incidents", "/app/citizen/profile", "/app/citizen/complaints", "/app/account"],
};
for (const [role, paths] of Object.entries(pages))
  test(`${role} portal loads authorized pages without API errors`, async ({
    page,
  }) => {
    test.skip(!process.env.TERA_E2E_URL, "Requires isolated E2E fixtures");
    const failures: string[] = [];
    page.on("response", (r) => {
      if (r.url().includes("/api/") && r.status() >= 400)
        failures.push(`${r.status()} ${r.url()}`);
    });
    await page.goto("/login");
    await page.getByLabel("Email address").fill(role + "@example.com");
    await page
      .getByLabel("Password", { exact: true })
      .fill("test-passphrase-123");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL((url) => url.pathname === home[role]);
    for (const path of paths) {
      await page.goto(path);
      await expect(
        page.getByRole("navigation", { name: "Workspace navigation" }),
      ).toBeVisible();
      await expect(page.getByRole("status").filter({ hasText: "Loading records" })).toHaveCount(0);
      await expect(page.getByRole("alert")).toHaveCount(0);
      if (path === "/app/system" && process.env.TERA_E2E_WORKER_MONITOR === "1") {
        const health = page.locator("dl.system-grid");
        for (const [label, state] of [["Readiness", "ready"], ["Recording volume", "up"], ["Object storage", "disabled"]]) {
          const row = health.locator(":scope > div").filter({ has: page.getByText(label, { exact: true }) });
          await expect(row.locator("dd")).toHaveText(state);
        }
        for (const label of ["Reservation worker", "Responder notification worker"]) {
          const row = health.locator(":scope > div").filter({ has: page.getByText(label, { exact: true }) });
          await expect(row.locator("dd")).toHaveText(/^Running · /);
        }
      }
      if (path === "/app/system" && process.env.TERA_E2E_BACKUP_FAILURE === "1") {
        const health = page.locator("dl.system-grid");
        const backup = health.locator(":scope > div").filter({ has: page.getByText("Database backup", { exact: true }) });
        const success = health.locator(":scope > div").filter({ has: page.getByText("Last successful backup", { exact: true }) });
        await expect(backup.locator("dd")).toHaveText("last attempt failed");
        await expect(success.locator("dd")).toHaveText(/\d/);
      }
    }
    if (["admin", "operator", "analyst"].includes(role)) {
      await page.goto("/app/dbms");
      await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
    }
    if (role !== "admin") {
      await page.goto("/app/resources");
      await expect(page.getByRole("heading", { name: "This area is not available to your role" })).toBeVisible();
    }
    expect(failures).toEqual([]);
    await page.setViewportSize({ width: 390, height: 844 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
  });
