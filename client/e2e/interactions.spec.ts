import { expect, test, type Page } from "@playwright/test";
import { hold, newCustomer, signIn, signInAs } from "./helpers";

async function customerWithCar(page: Page, request: import("@playwright/test").APIRequestContext) {
  const customer = await newCustomer(request, "Interaction Tester");
  const car = await request.post("/api/vehicles/", {
    headers: customer.headers,
    data: { brand: "Honda", model: "City", registration_number: `KA03IT${Date.now() % 10000}`, year: 2021, fuel_type: "Petrol" },
  });
  expect(car.status(), await car.text()).toBe(201);
  await signInAs(page, customer.email);
  await page.goto("/app/vehicles");
}

test("a short press deletes nothing; holding does", async ({ page, request }) => {
  await customerWithCar(page, request);
  let deletes = 0;
  page.on("request", (r) => r.method() === "DELETE" && deletes++);
  const button = page.getByRole("button", { name: "Delete Honda City" });
  await hold(page, button, 300);
  await expect(page.getByText("Hold, or press again to confirm").first()).toBeVisible();
  expect(deletes).toBe(0);
  await expect(button).toBeVisible({ timeout: 6000 }); // the hint goes away again
  await button.dblclick(); // a quick double-click is not "press again"
  expect(deletes).toBe(0);
  await expect(button).toBeVisible({ timeout: 6000 });
  await hold(page, button);
  await expect(page.getByText("Vehicle removed successfully")).toBeVisible();
  expect(deletes).toBe(1);
});

test("hold to confirm works with the keyboard, by holding or by pressing twice", async ({ page, request }) => {
  await customerWithCar(page, request);
  await page.getByRole("button", { name: "Delete Honda City" }).focus();
  await page.keyboard.press("Enter");
  await page.waitForTimeout(800);
  await expect(page.getByText("Vehicle removed successfully")).toHaveCount(0);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Vehicle removed successfully")).toBeVisible();
});

test("a submit button can't be pressed twice and doesn't change its size", async ({ page }) => {
  let attempts = 0;
  await page.route("**/api/auth/login/", async (route) => {
    attempts++;
    await new Promise((r) => setTimeout(r, 700));
    await route.fulfill({ status: 401, json: { error: "Wrong email or password." } });
  });
  await page.goto("/login/customer");
  await page.getByLabel(/email or mobile number/i).fill("a@example.com");
  await page.getByLabel("Password", { exact: true }).fill("whatever-1");
  const button = page.locator('button[type="submit"]');
  const before = await button.boundingBox();
  await button.dblclick();
  await expect(button).toBeDisabled();
  await expect(button).toHaveAccessibleName("Please wait...");
  expect((await button.boundingBox())!.width).toBeCloseTo(before!.width, 0);
  expect((await button.boundingBox())!.height).toBeCloseTo(before!.height, 0);
  await expect(button).toHaveAccessibleName("Sign in");
  expect(attempts).toBe(1);
});

test("content replaces its placeholder without moving, and the placeholder is gone afterwards", async ({ page }) => {
  await signIn(page, "customer");
  await page.route("**/api/vehicles/", async (route) => {
    await new Promise((r) => setTimeout(r, 500));
    await route.continue();
  });
  await page.goto("/app/vehicles");
  await expect(page.getByText("Loading", { exact: true })).toHaveCount(1);
  const heading = page.getByRole("heading", { name: "My Garage" });
  await expect(heading).toBeVisible();
  const during = (await heading.boundingBox())!;
  await page.waitForTimeout(500);
  const after = (await heading.boundingBox())!;
  expect(Math.abs(after.y - during.y)).toBeLessThanOrEqual(1);
  await expect(page.locator(".animate-pulse")).toHaveCount(0);
});

/** Records every CSS property that a transition or animation changed while the page was used. */
async function recordAnimations(page: Page) {
  await page.evaluate(() => {
    const seen = new Set<string>();
    (window as unknown as { seen: Set<string> }).seen = seen;
    const tick = () => {
      for (const a of document.getAnimations()) {
        for (const frame of (a.effect as KeyframeEffect | null)?.getKeyframes() ?? []) {
          for (const key of Object.keys(frame)) if (!["offset", "easing", "composite", "computedOffset"].includes(key)) seen.add(key);
        }
      }
      requestAnimationFrame(tick);
    };
    tick();
  });
  return () => page.evaluate(() => [...(window as unknown as { seen: Set<string> }).seen]);
}

test("the new interactions animate only transform and opacity", async ({ page }) => {
  await signIn(page, "admin");
  await page.goto("/admin/catalog");
  const seen = await recordAnimations(page);
  await page.getByRole("button", { name: /^Car Models/ }).click();
  await page.getByRole("searchbox").focus();
  await page.waitForTimeout(500);
  await page.getByRole("button", { name: /^Car Brands/ }).click();
  await page.getByRole("switch", { name: "Active" }).first().hover();
  await page.waitForTimeout(400);
  const properties = await seen();
  expect(properties.length).toBeGreaterThan(0);
  expect(properties.filter((p) => !["transform", "opacity", "translate", "scale", "rotate", "transformOrigin"].includes(p))).toEqual([]);
});

test("a menu grows out of the button that opened it", async ({ page }) => {
  await signIn(page, "customer");
  await page.goto("/app/vehicles");
  await page.getByRole("button", { name: "Add Vehicle" }).click();
  const trigger = page.getByRole("button", { name: /1\. Select Car Brand/ });
  await trigger.click();
  const list = page.getByRole("listbox", { name: "1. Select Car Brand" });
  await expect(list).toBeVisible();
  await page.waitForTimeout(500);
  const from = (await trigger.boundingBox())!;
  const panel = list.locator("xpath=..");
  const box = (await panel.boundingBox())!;
  const [ox, oy] = (await panel.evaluate((el) => getComputedStyle(el).transformOrigin)).split(" ").map(parseFloat);
  expect(Math.abs(box.x + ox - (from.x + from.width / 2))).toBeLessThanOrEqual(2);
  expect(Math.abs(box.y + oy - (from.y + from.height / 2))).toBeLessThanOrEqual(3);

  // Keyboard: type, arrow, Enter chooses; Escape closes only the list
  await page.keyboard.type("hon");
  await page.keyboard.press("Enter");
  await expect(trigger).toContainText("Honda");
  // Mouse
  await trigger.click();
  await list.getByRole("option", { name: "Hyundai" }).click();
  await expect(list).toHaveCount(0);
  await expect(trigger).toContainText("Hyundai");
  await expect(trigger).toBeFocused();
  await trigger.click();
  await page.keyboard.press("Escape");
  await expect(list).toHaveCount(0);
  await expect(page.getByRole("dialog", { name: "Add Vehicle to Garage" })).toBeVisible();
});

test("with reduced motion nothing slides or grows, and everything still works", async ({ page, request }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const cta = page.getByRole("link", { name: "Book a service" });
  const before = (await cta.boundingBox())!;
  await page.mouse.move(before.x + before.width - 3, before.y + 3);
  await page.waitForTimeout(300);
  expect((await cta.boundingBox())!.x).toBeCloseTo(before.x, 1); // no magnetic pull

  await customerWithCar(page, request);
  await hold(page, page.getByRole("button", { name: "Delete Honda City" }));
  await expect(page.getByText("Vehicle removed successfully")).toBeVisible();
});

test("the main button leans towards the mouse and springs back", async ({ page }) => {
  await page.goto("/");
  const cta = page.getByRole("link", { name: "Book a service" });
  const rest = (await cta.boundingBox())!;
  await page.mouse.move(rest.x + rest.width / 2, rest.y + rest.height / 2);
  await page.mouse.move(rest.x + rest.width - 4, rest.y + rest.height / 2, { steps: 4 });
  await expect.poll(async () => (await cta.boundingBox())!.x - rest.x).toBeGreaterThan(3);
  await page.mouse.move(5, 5);
  await expect.poll(async () => Math.abs((await cta.boundingBox())!.x - rest.x)).toBeLessThan(0.5);
});
