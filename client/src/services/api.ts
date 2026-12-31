import { USER_KEY, type User } from "../types";

const BASE = "";

export class ApiError extends Error {
  status: number;
  data?: Record<string, unknown>;
  constructor(status: number, message: string, data?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

const JWT_SHAPE = /^[A-Za-z0-9_-]{1,2000}\.[A-Za-z0-9_-]{1,4000}\.[A-Za-z0-9_-]{1,2000}$/;

/** The value if it is a JWT (three base64url parts), otherwise null. */
function jwtOrNull(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const match = JWT_SHAPE.exec(value);
  return match ? match[0] : null;
}

// The access token lives only in memory (never in browser storage, where any script could read it).
// After a page reload a new one comes from the session cookie, which scripts can't read at all.
let accessToken: string | null = null;
let refreshing: Promise<RefreshResult> | null = null;

/** "unavailable" = the server couldn't be asked, so the session may still be fine. */
type RefreshResult = "renewed" | "refused" | "unavailable";

// Tokens that older versions of the site kept in browser storage
const OLD_KEYS = ["doorstep_token", "doorstep_refresh_token"];

export function currentToken(): string | null {
  return accessToken;
}

/** True when someone signed in on this browser (their session may have ended since). */
export function hasSession(): boolean {
  return accessToken !== null || localStorage.getItem(USER_KEY) !== null;
}

/** Gets a new access token with the session cookie. Requests failing together share one refresh. */
function refreshAccessToken(): Promise<RefreshResult> {
  refreshing ??= (async (): Promise<RefreshResult> => {
    try {
      const res = await fetch(`${BASE}/api/auth/refresh/`, {
        method: "POST",
        credentials: "same-origin",
        signal: AbortSignal.timeout(20_000),
      });
      if (!res.ok) return res.status === 401 ? "refused" : "unavailable";
      const data = (await res.json()) as { access?: unknown };
      // Only ever use something shaped like a token, whatever the response contains
      const access = jwtOrNull(data.access);
      if (!access) return "refused";
      accessToken = access;
      return "renewed";
    } catch {
      return "unavailable";
    }
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

// These start a session, so they never need (or wait for) an earlier one
const SIGN_IN_PATH = /^\/api\/auth\/(login|register|google|bypass-login)\//;

/** Sends a request, getting a new access token first (after a reload) or once more (when it expired). */
async function sendAuthorized(path: string, init: RequestInit): Promise<Response> {
  const signedIn = hasSession() && !SIGN_IN_PATH.test(path);
  if (signedIn && !accessToken && (await refreshAccessToken()) === "unavailable") {
    throw new ApiError(503, "Couldn't reach the server. Please try again.");
  }
  const res = await send(path, init);
  if (res.status === 401 && signedIn) {
    const result = await refreshAccessToken();
    if (result === "renewed") return send(path, init);
    if (result === "unavailable") throw new ApiError(503, "Couldn't reach the server. Please try again.");
  }
  return res;
}

function send(path: string, init: RequestInit): Promise<Response> {
  const token = currentToken();
  const headers = new Headers(init.headers);

  if (!(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const isUpload = init.body instanceof FormData;
  return withRetries(!init.method || init.method === "GET", () =>
    fetch(`${BASE}${path}`, { ...init, headers, signal: init.signal ?? AbortSignal.timeout(isUpload ? 120_000 : 30_000) }),
  );
}

const RETRY_PAUSES_MS = [500, 1500];

/**
 * Reading may be repeated when the server is briefly unreachable, e.g. while it restarts. Anything that
 * changes data is sent once: it may have worked although the answer was lost.
 */
async function withRetries(mayRepeat: boolean, request: () => Promise<Response>): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    const last = !mayRepeat || attempt >= RETRY_PAUSES_MS.length;
    try {
      const res = await request();
      // A 502 with JSON is the API saying that a map service failed; only a proxy's own 502 is temporary
      const temporary = res.status === 503 || res.status === 504 || (res.status === 502 && !res.headers.get("Content-Type")?.includes("json"));
      if (last || !temporary) return res;
    } catch (err) {
      const timedOut = err instanceof DOMException && err.name === "TimeoutError";
      if (last || timedOut) {
        throw new ApiError(0, timedOut ? "The server took too long to answer. Please try again." : "Couldn't reach the server. Check your connection and try again.");
      }
    }
    // Randomised, so all open pages don't come back at the same moment
    await new Promise((resolve) => setTimeout(resolve, RETRY_PAUSES_MS[attempt] * (0.5 + Math.random())));
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await apiPage<T>(path, init)).data;
}

function numberHeader(res: Response, name: string): number | null {
  const value = res.headers.get(name);
  return value ? Number(value) : null;
}

/** Like api(), and also tells whether a long list continues on another page. */
export async function apiPage<T>(path: string, init: RequestInit = {}): Promise<{ data: T; nextPage: number | null; total: number | null }> {
  const res = await sendAuthorized(path, init);
  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    const errorMsg =
      (data as { error?: string; detail?: string; message?: string }).error ||
      (data as { detail?: string }).detail ||
      (data as { message?: string }).message ||
      "Request failed";
    throw new ApiError(res.status, errorMsg, data as Record<string, unknown>);
  }

  return { data: data as T, nextPage: numberHeader(res, "X-Next-Page"), total: numberHeader(res, "X-Total-Count") };
}

/** True when the server says the session is no longer valid (as opposed to a network hiccup). */
export function isSignedOutError(err: unknown): boolean {
  return err instanceof ApiError && err.status === 401;
}

/** Ends the session on the server and removes its cookie. Works after clearSession(). */
export async function endServerSession(): Promise<void> {
  await fetch(`${BASE}/api/auth/logout/`, { method: "POST", credentials: "same-origin", keepalive: true }).catch(() => undefined);
}

/** Downloads an authenticated file (e.g. an invoice PDF) and hands it to the browser as a download. */
export async function downloadFile(path: string, filename: string) {
  const res = await sendAuthorized(path, {});
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, (data as { error?: string }).error || "Download failed");
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** After a password change: the old tokens stopped working and the server sent a new one. */
export function replaceToken(token: string) {
  accessToken = jwtOrNull(token);
}

export function saveSession(token: string, user: User) {
  replaceToken(token);
  OLD_KEYS.forEach((key) => localStorage.removeItem(key));
  // Standardize role to lowercase for frontend routes
  const normalizedUser: User = {
    ...user,
    role: (user.role.toLowerCase() as User["role"]),
    name: user.name || user.email?.split("@")[0] || user.phone || "User",
  };
  localStorage.setItem(USER_KEY, JSON.stringify(normalizedUser));
}

export function clearSession() {
  accessToken = null;
  OLD_KEYS.forEach((key) => localStorage.removeItem(key));
  localStorage.removeItem(USER_KEY);
}

export function readUser(): User | null {
  const raw = localStorage.getItem(USER_KEY);
  return raw ? (JSON.parse(raw) as User) : null;
}
