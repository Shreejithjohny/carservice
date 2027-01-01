import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signIn, stubMapStyle } from "./helpers";

// WCAG 2.1 A and AA rules that a program can check: labels, roles, contrast, keyboard access and so on
async function check(page: Page, path: string) {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Loading", { exact: true })).toHaveCount(0);
  await page.waitForTimeout(400); // fades finished
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  // The initials in the profile photo button are hidden from screen readers; axe still compares them with its label
  const isPhotoInitials = (rule: string, html: string) => rule === "label-content-name-mismatch" && html.includes('aria-label="Profile photo"');
  const found = violations.flatMap((v) => v.nodes.filter((n) => !isPhotoInitials(v.id, n.html)).map((n) => `${path} ${v.id}: ${n.target.join(" ")} | ${n.failureSummary?.split("\n")[1]?.trim()}`));
  expect.soft(found).toEqual([]);
}

const PUBLIC = ["/", "/login/customer", "/register", "/forgot-password", "/privacy", "/terms", "/refunds", "/cookies", "/contact", "/unsubscribe/x"];
const CUSTOMER = ["", "/vehicles", "/book", "/track", "/history", "/estimate", "/health", "/approvals", "/invoices", "/notifications", "/account"].map((p) => `/app${p}`);
const ADMIN = ["", "/catalog", "/analytics", "/staff", "/bookings", "/invoices"].map((p) => `/admin${p}`);

for (const theme of ["light", "dark"] as const) {
  test.describe(theme, () => {
    test.beforeEach(async ({ page }) => {
      await stubMapStyle(page);
      await page.addInitScript((t) => localStorage.setItem("doorstep_theme", t), theme);
    });
    test("public pages", async ({ page }) => {
      for (const path of PUBLIC) await check(page, path);
    });
    test("customer pages", async ({ page }) => {
      test.setTimeout(120_000);
      await signIn(page, "customer");
      for (const path of CUSTOMER) await check(page, path);
    });
    test("staff pages", async ({ page }) => {
      test.setTimeout(120_000);
      await signIn(page, "admin");
      for (const path of ADMIN) await check(page, path);
      await signIn(page, "driver");
      await check(page, "/driver");
    });
  });
}

test("the cookie banner has no accessibility faults", async ({ page }) => {
  await page.addInitScript(() => localStorage.removeItem("doorstep_consent"));
  await check(page, "/login/customer");
});

test("a dialog keeps the keyboard inside, closes with Escape and gives the focus back", async ({ page }) => {
  await signIn(page, "customer");
  const opener = page.getByRole("button", { name: "Change password" });
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Change password" });
  await expect(dialog).toBeVisible();
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab");
    expect(await dialog.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();
});

test("'Skip to content' is the first stop and works", async ({ page }) => {
  await signIn(page, "customer");
  await page.goto("/app/vehicles");
  await expect(page.getByRole("heading", { name: "My Garage" })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
});

test("on a phone every page and 'Sign out' can be reached", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 720 });
  await signIn(page, "customer");
  const more = page.getByRole("button", { name: "More" });
  await more.click();
  await page.getByRole("link", { name: "Invoices" }).click();
  await expect(page).toHaveURL(/\/app\/invoices$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0); // the menu closed
  for (const path of ["/app", "/app/book", "/app/account", "/app/track"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
  }
  await more.click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login\/customer$/);
});
