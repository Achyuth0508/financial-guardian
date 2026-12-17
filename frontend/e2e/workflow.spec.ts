import { expect, test, type Page } from "@playwright/test";

// Runs against the live stack (docker compose up) with seeded synthetic data.
// It does not call the language model: the policy question used here is
// off-topic so the assistant must answer "no match" from retrieval alone.

const DOMAIN = "demo.financial-guardian.example";

async function signIn(page: Page, who: "senior" | "analyst" | "auditor" | "admin") {
  await page.goto("/login");
  await page.getByLabel("Email").fill(`${who}@${DOMAIN}`);
  await page.getByLabel("Password").fill(process.env.DEMO_USER_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/command-center/);
}

test("command center loads real queue data and opens a case", async ({ page }) => {
  await signIn(page, "senior");
  await expect(page.getByText("Prioritized Review Queue")).toBeVisible();
  const firstCase = page.locator("text=/FG-2026-\\d{5}/").first();
  await expect(firstCase).toBeVisible();
  for (const panel of ["Source-Grounded AI Summary", "Compliance Evidence Packet", "Internal Policy Assistant",
                       "Human Approval Lane", "Reviewer Confidence", "Pilot Metrics"]) {
    await expect(page.getByText(panel, { exact: false }).first()).toBeVisible();
  }
  await page.goto("/investigations/FG-2026-00003");
  await expect(page.getByRole("heading", { name: "FG-2026-00003" })).toBeVisible();
  await expect(page.getByRole("link", { name: /pdf/i })).toHaveAttribute("href", /report\?format=pdf/);
});

test("policy assistant refuses to answer when nothing relevant is retrieved", async ({ page }) => {
  await signIn(page, "analyst");
  await page.goto("/policies");
  const box = page.getByPlaceholder(/Ask about monitoring/);
  await box.fill("What is the best recipe for chocolate cake?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByText(/no (relevant|matching)|not covered|insufficient/i).first()).toBeVisible({ timeout: 30_000 });
});

test("auditor verifies the audit chain; analyst cannot see the audit log", async ({ page, context }) => {
  await signIn(page, "auditor");
  await page.goto("/reporting-audit");
  await page.getByRole("button", { name: "Verify audit chain" }).click();
  await expect(page.getByText("Chain intact")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Execution history")).toBeVisible();
  await context.clearCookies();
  await signIn(page, "analyst");
  await page.goto("/reporting-audit");
  await expect(page.getByText("Audit access required")).toBeVisible();
});

test("report export downloads a PDF through the authenticated proxy", async ({ page }) => {
  await signIn(page, "senior");
  const res = await page.request.get("/api/proxy/investigations/FG-2026-00003/report?format=pdf");
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("application/pdf");
  expect((await res.body()).subarray(0, 4).toString()).toBe("%PDF");
});

test("unauthenticated visitors are redirected to sign-in", async ({ page }) => {
  await page.goto("/review-queue");
  await expect(page).toHaveURL(/login/);
});
