// Load test for the three heaviest reads: the staff booking list, a customer's bookings and their invoices.
// Run it against a local or staging copy, never the live site. See load/README.md.
import http from "k6/http";
import { check, fail, sleep } from "k6";
import { Trend } from "k6/metrics";

const BASE = (__ENV.BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const PASSWORD = __ENV.PASSWORD || fail("Set PASSWORD to the test users' password.");
const ADMIN = __ENV.ADMIN || "admin@smartdoorstep.com";
const CUSTOMERS = (__ENV.CUSTOMERS || "customer@smartdoorstep.com").split(",");
const VUS = Number(__ENV.VUS || 30);
const HOLD = __ENV.HOLD || "40s";

if (!/^https?:\/\/(127\.0\.0\.1|localhost)(:|$)/.test(BASE) && __ENV.STAGING !== "yes") {
  fail(`${BASE} is not on this computer. If it is a staging copy, add -e STAGING=yes.`);
}

const adminVus = Math.max(1, Math.round(VUS / 6));
const stages = (target) => [{ duration: "10s", target }, { duration: HOLD, target }, { duration: "5s", target: 0 }];
const scenario = (exec, target) => ({ executor: "ramping-vus", exec, startVUs: 0, stages: stages(target), gracefulRampDown: "5s" });

const staffBookings = new Trend("staff_bookings_ms", true);
const customerBookings = new Trend("customer_bookings_ms", true);
const customerInvoices = new Trend("customer_invoices_ms", true);

export const options = {
  scenarios: { staff: scenario("staff", adminVus), customers: scenario("customers", VUS - adminVus) },
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  // The budgets: k6 ends with an error when one is missed
  thresholds: {
    http_req_failed: ["rate<0.01"],
    checks: ["rate>0.99"],
    staff_bookings_ms: ["p(95)<800"],
    customer_bookings_ms: ["p(95)<400"],
    customer_invoices_ms: ["p(95)<400"],
  },
};

function token(identifier) {
  const res = http.post(`${BASE}/api/auth/login/`, JSON.stringify({ identifier, password: PASSWORD }), { headers: { "Content-Type": "application/json" } });
  if (res.status !== 200) fail(`Could not sign in ${identifier}: ${res.status} ${res.body}`);
  return res.json("access");
}

// Sign-in allows 30 tries a minute, so use at most 29 customers
export function setup() {
  return { admin: token(ADMIN), customers: CUSTOMERS.map(token) };
}

function read(path, access, trend) {
  const res = http.get(`${BASE}${path}`, { headers: { Authorization: `Bearer ${access}`, "Accept-Encoding": "gzip" }, tags: { name: path } });
  trend.add(res.timings.duration);
  check(res, { "answered 200 with a list": (r) => r.status === 200 && r.body.startsWith("[") });
}

// One pause a second keeps each user under the site's limit of 600 requests a minute
export function staff(data) {
  read("/api/service-center/bookings/", data.admin, staffBookings);
  sleep(1);
}

export function customers(data) {
  const access = data.customers[__VU % data.customers.length];
  read("/api/bookings/", access, customerBookings);
  read("/api/invoices/", access, customerInvoices);
  sleep(1);
}
