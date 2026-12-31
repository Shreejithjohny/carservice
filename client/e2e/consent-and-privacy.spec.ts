import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";
import { hold, newCustomer, PASSWORD, signInAs, stubMapStyle } from "./helpers";

test.use({ storageState: { cookies: [], origins: [] } }); // a visitor who has not answered yet

/** Every request that leaves our own server. */
function watchOutside(page: Page) {
  const outside: string[] = [];
  page.on("request", (r) => {
    const url = new URL(r.url());
    if (url.protocol.startsWith("http") && url.hostname !== "127.0.0.1") outside.push(url.hostname);
  });
  return outside;
}

const banner = (page: Page) => page.getByRole("region", { name: "Optional services on this site" });

test("nothing is loaded from other companies before consent, or after saying no", async ({ page, request }) => {
  const outside = watchOutside(page);
  // A server with Google sign-in set up
  await page.route("**/api/health-check/", async (route) => {
    const res = await route.fetch();
    await route.fulfill({ response: res, json: { ...(await res.json()), google_client_id: "test.apps.googleusercontent.com" } });
  });
  const customer = await newCustomer(request, "Consent Tester");

  await page.goto("/");
  await expect(banner(page)).toBeVisible();
  // Both answers look alike
  const [no, yes] = [banner(page).getByRole("button", { name: "Reject optional" }), banner(page).getByRole("button", { name: "Accept all" })];
  expect(await no.getAttribute("class")).toBe(await yes.getAttribute("class"));

  await signInAs(page, customer.email); // works without answering
  await page.goto("/app/book");
  await page.waitForTimeout(800);
  expect(outside).toEqual([]);

  await no.click();
  await expect(banner(page)).toHaveCount(0);
  await page.reload();
  await expect(banner(page)).toHaveCount(0); // the answer is remembered
  await page.goto("/login/customer");
  await page.waitForTimeout(800);
  expect(outside).toEqual([]);

  // Choosing Google on the sign-in page loads Google, and only Google
  await page.route("https://accounts.google.com/**", (route) => route.fulfill({ contentType: "text/javascript", body: "" }));
  await page.goto("/register");
  await expect(page.getByRole("button", { name: "Use Google sign-in" })).toHaveCount(0); // first the two boxes
  await page.getByRole("checkbox", { name: /I agree to the Terms/ }).check();
  await page.getByRole("checkbox", { name: /18 or older/ }).check();
  await page.getByRole("button", { name: "Use Google sign-in" }).click();
  await expect.poll(() => outside).toEqual(["accounts.google.com"]);
});

test("the map loads only after 'Show the map', and the choice can be changed", async ({ page, request }) => {
  await stubMapStyle(page);
  const outside = watchOutside(page);
  const customer = await newCustomer(request, "Map Tester");
  const vehicle = await request.post("/api/vehicles/", { headers: customer.headers, data: { brand: "Maruti", model: "Swift", registration_number: `KA05MT${Date.now() % 10000}`, year: 2022, fuel_type: "Petrol" } });
  expect(vehicle.status(), await vehicle.text()).toBe(201);
  await signInAs(page, customer.email);
  await page.goto("/app/book");
  await expect(page.getByLabel("Search for a place")).toBeVisible(); // the address works without a map
  expect(outside).toEqual([]);
  await page.getByRole("button", { name: "Show the map" }).click();
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  expect(new Set(outside)).toEqual(new Set(["tiles.openfreemap.org"]));

  await page.goto("/cookies");
  await page.getByRole("switch", { name: "Maps" }).click();
  await expect(page.getByRole("switch", { name: "Maps" })).not.toBeChecked();
  await page.goto("/app/book");
  await expect(page.getByRole("button", { name: "Show the map" })).toBeVisible();
});

test("signing up needs both boxes, which start empty", async ({ page }) => {
  await page.goto("/register");
  const [terms, adult] = [page.getByRole("checkbox", { name: /I agree to the Terms/ }), page.getByRole("checkbox", { name: /18 or older/ })];
  await expect(terms).not.toBeChecked();
  await expect(adult).not.toBeChecked();

  await page.getByLabel("Full Name").fill("Asha Rao");
  await page.getByLabel("Email address").fill(`asha.${Date.now()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  let sent = 0;
  page.on("request", (r) => r.url().endsWith("/api/auth/register/") && sent++);
  await terms.check();
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page).toHaveURL(/\/register$/);
  expect(sent).toBe(0);

  await adult.check();
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page).toHaveURL(/\/app$/);
  expect(sent).toBe(1);
});

test("a customer turns reminders off, downloads their data and deletes the account", async ({ page, request }) => {
  const customer = await newCustomer(request, "Leaving Customer");
  await signInAs(page, customer.email);
  await banner(page).getByRole("button", { name: "Reject optional" }).click();
  await page.goto("/app/account");

  const reminders = page.getByRole("switch", { name: "Service reminders" });
  await expect(reminders).toBeChecked();
  await reminders.click();
  await expect(reminders).not.toBeChecked();
  await page.reload();
  await expect(reminders).not.toBeChecked();

  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download my data" }).click()]);
  const data = await readFile(await download.path(), "utf8");
  expect(data).toContain(customer.email);
  expect(data).not.toMatch(/pbkdf2|argon2|"password"/);

  await page.getByRole("button", { name: "Delete my account" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete your account?" });
  await dialog.getByLabel("Your password").fill("wrong-password-1");
  await hold(page, dialog.getByRole("button", { name: "Hold to delete" }));
  await expect(dialog.getByRole("alert")).toBeVisible();
  await dialog.getByLabel("Your password").fill(PASSWORD);
  await hold(page, dialog.getByRole("button", { name: "Hold to delete" }));
  await expect(page.getByText("Your account has been deleted")).toBeVisible();

  const login = await request.post("/api/auth/login/", { data: { identifier: customer.email, password: PASSWORD } });
  expect(login.status()).toBeGreaterThanOrEqual(400);
  expect((await request.get("/api/auth/me/", { headers: customer.headers })).status()).toBe(401);
});
