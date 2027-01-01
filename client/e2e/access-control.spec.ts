import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { ACCOUNTS, newCustomer, PASSWORD, signInAs } from "./helpers";

// A normal customer ("Mallory") tries to open the admin area and to change another customer's records,
// first through the site itself and then with direct API calls.

async function tokenFor(request: APIRequestContext, identifier: string) {
  const login = await request.post("/api/auth/login/", { data: { identifier, password: PASSWORD } });
  return { Authorization: `Bearer ${(await login.json()).access}` };
}

/** A request sent from inside the page with the visitor's own session, as from the browser's console. */
function fromPage(page: Page, method: string, path: string, body?: object) {
  return page.evaluate(
    async ([method, path, body]) => {
      const { access } = await (await fetch("/api/auth/refresh/", { method: "POST" })).json();
      const res = await fetch(path as string, {
        method: method as string,
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${access}` },
        body: body ? JSON.stringify(body) : undefined,
      });
      return res.status;
    },
    [method, path, body] as const,
  );
}

test("a visitor without an account is sent to sign in, and the API answers 401", async ({ page, request }) => {
  for (const path of ["/admin", "/admin/invoices", "/app/track", "/driver", "/mechanic"]) {
    await page.goto(path);
    await expect(page, path).toHaveURL(/\/login\//);
  }
  for (const path of ["/api/bookings/", "/api/invoices/", "/api/admin/dashboard-stats/", "/api/service-center/bookings/", "/api/staff/", "/api/auth/me/", "/api/auth/my-data/"]) {
    expect((await request.get(path)).status(), path).toBe(401);
  }
});

test("a customer can't open admin, driver or mechanic pages", async ({ page, request }) => {
  const mallory = await newCustomer(request, "Mallory One");
  await signInAs(page, mallory.email);
  const adminCalls: string[] = [];
  page.on("request", (r) => /\/api\/(admin|staff|service-center)\//.test(r.url()) && adminCalls.push(r.url()));

  for (const [path, signIn] of [["/admin", "admin"], ["/admin/staff", "admin"], ["/admin/bookings", "admin"], ["/driver", "driver"], ["/mechanic", "mechanic"]]) {
    await page.goto(path);
    await expect(page, path).toHaveURL(new RegExp(`/login/${signIn}$`));
  }
  expect(adminCalls, "no admin data was even asked for").toEqual([]);

  // Editing the role stored in the browser opens the frame of the page at most: the server decides
  await page.goto("/app");
  await page.evaluate(() => {
    const user = JSON.parse(localStorage.getItem("doorstep_user")!);
    localStorage.setItem("doorstep_user", JSON.stringify({ ...user, role: "admin" }));
  });
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/login\/admin$/);
});

test("a customer's direct calls to staff APIs get 403, and a made-up role is ignored", async ({ page, request }) => {
  const mallory = await newCustomer(request, "Mallory Two");
  for (const path of ["/api/admin/dashboard-stats/", "/api/service-center/bookings/", "/api/service-center/employees/", "/api/staff/"]) {
    expect((await request.get(path, { headers: mallory.headers })).status(), path).toBe(403);
  }
  const staff = { name: "Fake", email: "fake@example.com", password: PASSWORD, role: "DRIVER" };
  expect((await request.post("/api/staff/", { headers: mallory.headers, data: staff })).status()).toBe(403);

  await signInAs(page, mallory.email);
  await fromPage(page, "PATCH", "/api/auth/me/", { role: "ADMIN", is_superuser: true, is_staff: true }); // unknown fields are ignored
  const me = await (await request.get("/api/auth/me/", { headers: mallory.headers })).json();
  expect(me.role.toUpperCase()).toBe("CUSTOMER");
  expect(await fromPage(page, "GET", "/api/admin/dashboard-stats/")).toBe(403);
});

test("a customer can't see or change another customer's vehicle, booking or invoice", async ({ page, request }) => {
  const admin = await tokenFor(request, ACCOUNTS.admin);
  const victim = await tokenFor(request, ACCOUNTS.customer);
  const mallory = await newCustomer(request, "Mallory Three");
  const [vehicle] = await (await request.get("/api/vehicles/", { headers: victim })).json();
  expect(vehicle, "the demo customer has a car").toBeTruthy();

  // A booking of the victim's to attack
  const [service] = await (await request.get("/api/service-types/", { headers: victim })).json();
  const [center] = await (await request.get("/api/service-centers/", { headers: victim })).json();
  const day = new Date(Date.now() + 9 * 86400_000).toISOString().slice(0, 10);
  const { slots } = await (await request.get(`/api/service-centers/${center.id}/slots/?date=${day}`, { headers: victim })).json();
  const booking = await (
    await request.post("/api/bookings/", {
      headers: victim,
      data: {
        vehicle: vehicle.id, service_type: service.id, service_center: center.id, pickup_address: "Victim's home", contact_phone: "9845012345",
        preferred_date: day, preferred_time: slots.find((s: { is_full: boolean }) => !s.is_full).time,
      },
    })
  ).json();
  expect(booking.id).toBeTruthy();

  // On the site: the other customer's records appear nowhere
  await signInAs(page, mallory.email);
  await page.goto("/app/vehicles");
  await expect(page.getByText("No vehicles in garage")).toBeVisible();
  await page.goto("/app/track");
  await expect(page.getByText("No bookings found")).toBeVisible();
  await expect(page.getByText(booking.booking_reference)).toHaveCount(0);

  // From the browser's console and with direct calls: refused, whatever the method
  const attacks: [string, string, object?][] = [
    ["GET", `/api/bookings/${booking.id}/`],
    ["GET", `/api/bookings/${booking.id}/tracking/`],
    ["PATCH", `/api/bookings/${booking.id}/`, { status: "Cancelled" }],
    ["GET", `/api/vehicles/${vehicle.id}/`],
    ["PATCH", `/api/vehicles/${vehicle.id}/`, { nickname: "stolen" }],
    ["DELETE", `/api/vehicles/${vehicle.id}/`],
    ["PATCH", `/api/service-center/bookings/${booking.id}/`, { status: "Confirmed" }],
  ];
  const invoices = await (await request.get("/api/invoices/", { headers: admin })).json();
  if (invoices.length) attacks.push(["GET", `/api/invoices/${invoices[0].id}/pdf/`], ["POST", `/api/invoices/${invoices[0].id}/pay/`, { method: "UPI", upi_id: "a@okbank" }]);
  for (const [method, path, data] of attacks) {
    expect([403, 404], `${method} ${path} from the page`).toContain(await fromPage(page, method, path, data));
    expect([403, 404], `${method} ${path} directly`).toContain((await request.fetch(path, { method, data, headers: mallory.headers })).status());
  }

  // Nothing changed
  const after = await (await request.get(`/api/bookings/${booking.id}/`, { headers: victim })).json();
  expect((after.booking ?? after).status).toBe("Pending");
  const cars = await (await request.get("/api/vehicles/", { headers: victim })).json();
  expect(cars.find((v: { id: number }) => v.id === vehicle.id).nickname).toBe(vehicle.nickname);
});
