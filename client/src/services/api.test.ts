import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { User } from "../types";
import { api, ApiError, apiPage, clearSession, currentToken, isSignedOutError, saveSession } from "./api";

const store = new Map<string, string>();
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// Token-shaped values (three base64url parts), as the server issues them
const OLD = "aGVhZGVy.b2xkLWFjY2Vzcw.c2ln";
const NEW = "aGVhZGVy.bmV3LWFjY2Vzcw.c2ln";
const USER = { id: 1, email: "a@example.com", role: "customer", name: "A" } as unknown as User;

beforeEach(() => {
  store.clear();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
  });
  clearSession(); // forget the previous test's token
});
afterEach(() => vi.unstubAllGlobals());

function authHeader(call: unknown[]) {
  return new Headers((call[1] as RequestInit).headers).get("Authorization");
}

const isRefresh = (call: unknown[]) => call[0] === "/api/auth/refresh/";

/** A server that accepts only the NEW token and hands it out on refresh. */
function serverWithSession() {
  return vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/auth/refresh/") return json(200, { access: NEW });
    return new Headers(init?.headers).get("Authorization") === `Bearer ${NEW}` ? json(200, { ok: true }) : json(401, { detail: "Token expired" });
  });
}

describe("api", () => {
  it("keeps tokens out of browser storage and removes ones an older version left there", () => {
    store.set("doorstep_token", "x");
    store.set("doorstep_refresh_token", "y");
    saveSession(NEW, USER);
    expect(currentToken()).toBe(NEW);
    expect([...store.keys()]).toEqual(["doorstep_user"]);
    expect(store.get("doorstep_user")).not.toContain(NEW);
  });

  it("renews an expired access token and repeats the request", async () => {
    saveSession(OLD, USER);
    const fetchMock = serverWithSession();
    vi.stubGlobal("fetch", fetchMock);
    await expect(api("/api/bookings/")).resolves.toEqual({ ok: true });
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(["/api/bookings/", "/api/auth/refresh/", "/api/bookings/"]);
    expect(authHeader(fetchMock.mock.calls[2])).toBe(`Bearer ${NEW}`);
    // The next request uses it straight away, without another refresh
    await api("/api/bookings/");
    expect(fetchMock.mock.calls.filter(isRefresh)).toHaveLength(1);
    clearSession();
    expect(currentToken()).toBeNull();
  });

  it("after a page reload gets one token for all requests, before sending them", async () => {
    store.set("doorstep_user", JSON.stringify(USER));
    const fetchMock = serverWithSession();
    vi.stubGlobal("fetch", fetchMock);
    await Promise.all([api("/a"), api("/b"), api("/c")]);
    expect(fetchMock.mock.calls.filter(isRefresh)).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it("refreshes once when several requests fail together", async () => {
    saveSession(OLD, USER);
    const fetchMock = serverWithSession();
    vi.stubGlobal("fetch", fetchMock);
    await Promise.all([api("/a"), api("/b"), api("/c")]);
    expect(fetchMock.mock.calls.filter(isRefresh)).toHaveLength(1);
  });

  it("reports a signed-out error when the session is refused", async () => {
    saveSession(OLD, USER);
    vi.stubGlobal("fetch", vi.fn(async () => json(401, { detail: "Token is invalid" })));
    const err = await api("/api/auth/me/").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(isSignedOutError(err)).toBe(true);
  });

  it("never uses a refresh answer that is not token-shaped", async () => {
    saveSession(OLD, USER);
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url === "/api/auth/refresh/" ? json(200, { access: "<script>alert(1)</script>" }) : json(401, {}),
    ));
    await expect(api("/api/bookings/")).rejects.toBeInstanceOf(ApiError);
    expect(currentToken()).toBe(OLD);
  });

  it("does not try to refresh a wrong-password answer, even with an old session around", async () => {
    store.set("doorstep_user", JSON.stringify(USER));
    const fetchMock = vi.fn(async () => json(401, { error: "Invalid email or password." }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api("/api/auth/login/", { method: "POST", body: "{}" })).rejects.toThrow("Invalid email or password.");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("a network failure or a restarting server is not a sign-out", async () => {
    store.set("doorstep_user", JSON.stringify(USER));
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    expect(isSignedOutError(await api("/api/auth/me/").catch((e: unknown) => e))).toBe(false);
    vi.stubGlobal("fetch", vi.fn(async () => json(502, {})));
    expect(isSignedOutError(await api("/api/auth/me/").catch((e: unknown) => e))).toBe(false);
  });
});

describe("when the server is briefly unreachable", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  async function run(answers: (Response | Error)[], init?: RequestInit) {
    const fetchMock = vi.fn(async () => {
      const next = answers.shift();
      if (next instanceof Error) throw next;
      return next as Response;
    });
    vi.stubGlobal("fetch", fetchMock);
    const result = api("/api/service-types/", init).catch((e: ApiError) => e);
    await vi.runAllTimersAsync();
    return { result: await result, calls: fetchMock.mock.calls.length };
  }

  it("repeats reading, but never a request that changes something", async () => {
    const offline = new TypeError("Failed to fetch");
    expect(await run([offline, json(503, {}), json(200, { ok: true })])).toEqual({ result: { ok: true }, calls: 3 });
    const post = await run([offline, json(200, {})], { method: "POST" });
    expect(post.calls).toBe(1);
    expect(post.result).toMatchObject({ status: 0, message: expect.stringContaining("Couldn't reach the server") });
  });

  it("does not repeat after the API's own answer that a map service failed", async () => {
    expect((await run([json(502, { error: "Address search is unavailable" })])).calls).toBe(1);
  });
});

describe("long lists", () => {
  it("reports whether there is another page", async () => {
    vi.stubGlobal("fetch", async () => new Response("[1]", { headers: { "X-Next-Page": "2", "X-Total-Count": "300" } }));
    expect(await apiPage("/api/bookings/")).toEqual({ data: [1], nextPage: 2, total: 300 });
    vi.stubGlobal("fetch", async () => new Response("[1]", { headers: { "X-Total-Count": "1" } }));
    expect(await apiPage("/api/bookings/")).toEqual({ data: [1], nextPage: null, total: 1 });
  });
});
