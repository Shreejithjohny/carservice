import { expect, type APIRequestContext, type Locator, type Page } from "@playwright/test";

export const PASSWORD = process.env.E2E_PASSWORD ?? "";

export const ACCOUNTS = {
  customer: "customer@smartdoorstep.com",
  admin: "admin@smartdoorstep.com",
  driver: "driver@smartdoorstep.com",
} as const;

const HOME = { customer: "/app", admin: "/admin", driver: "/driver" } as const;

/**
 * Serve a tiny stand-in for the OpenFreeMap style, so the tests don't depend on an outside map
 * server. The map engine, markers and our code all still run for real.
 */
export async function stubMapStyle(page: Page) {
  await page.route("**/styles/liberty", (route) =>
    route.fulfill({ json: { version: 8, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef0f3" } }] } })
  );
}

/** Sign in through the real sign-in page with email + password. */
export async function signIn(page: Page, role: keyof typeof ACCOUNTS) {
  await page.goto(`/login/${role}`);
  await page.getByLabel(/email or mobile number/i).fill(ACCOUNTS[role]);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  // Anchored to the whole path: "/login/admin" also ends in "/admin"
  await expect(page).toHaveURL(new RegExp(`^https?://[^/]+${HOME[role]}$`));
}

/** Press and hold a "hold to confirm" button until it has filled up. */
export async function hold(page: Page, button: Locator, ms = 1500) {
  await button.scrollIntoViewIfNeeded();
  const box = (await button.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(ms);
  await page.mouse.up();
}

/** The booking form starts without an address: nobody's car is where a default would say it is. */
export async function fillAddress(page: Page) {
  await page.getByRole("button", { name: "Indiranagar", exact: false }).first().click();
}

/** A new customer made through the API, for tests that need an account of their own. */
export async function newCustomer(request: APIRequestContext, name: string) {
  const email = `${name.toLowerCase().replaceAll(" ", ".")}.${Date.now()}@example.com`;
  const res = await request.post("/api/auth/register/", { data: { name, email, password: PASSWORD, accept_terms: true, confirm_adult: true } });
  expect(res.status(), await res.text()).toBe(201);
  return { email, headers: { Authorization: `Bearer ${(await res.json()).access}` } };
}

export async function signInAs(page: Page, email: string) {
  await page.goto("/login/customer");
  await page.getByLabel(/email or mobile number/i).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/app$/);
}
