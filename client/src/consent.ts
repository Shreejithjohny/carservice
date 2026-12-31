import { useSyncExternalStore } from "react";

/**
 * What the visitor allowed. Only services that aren't needed for the site to work are asked about; they
 * are not loaded at all until allowed. The choice is kept in this browser for a year, then asked again.
 */
export type OptionalService = "maps" | "google";
export type Consent = Readonly<Record<OptionalService, boolean> & { decided: boolean }>;

const KEY = "doorstep_consent";
const YEAR_MS = 365 * 24 * 60 * 60 * 1000;
export const NOTHING_YET: Consent = { maps: false, google: false, decided: false };

export function parseConsent(raw: string | null, now = Date.now()): Consent {
  try {
    const saved = JSON.parse(raw ?? "null") as Partial<Record<string, unknown>> | null;
    if (!saved || typeof saved.at !== "number" || saved.at > now || now - saved.at > YEAR_MS) return NOTHING_YET;
    // Only a clear yes counts
    return { maps: saved.maps === true, google: saved.google === true, decided: saved.decided === true };
  } catch {
    return NOTHING_YET;
  }
}

function read(): Consent {
  try {
    return parseConsent(localStorage.getItem(KEY));
  } catch {
    return NOTHING_YET; // storage blocked
  }
}

let current: Consent = typeof localStorage === "undefined" ? NOTHING_YET : read();
const listeners = new Set<() => void>();

function set(next: Consent) {
  const withdrawn = (current.maps && !next.maps) || (current.google && !next.google);
  current = next;
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...next, at: Date.now() }));
  } catch {
    // not fatal: it counts until the page is closed
  }
  listeners.forEach((tell) => tell());
  // A script that already runs can only be removed by loading the page again
  if (withdrawn && (window as { google?: unknown }).google) window.location.reload();
}

/** The banner or the settings: a decision about everything. */
export const decide = (choice: Record<OptionalService, boolean>) => set({ ...choice, decided: true });

/** A button such as "Show the map": allows this one service; the banner still asks about the rest. */
export const allow = (service: OptionalService) => set({ ...current, [service]: true });

function subscribe(listener: () => void) {
  const onStorage = (e: StorageEvent) => {
    if (e.key !== KEY) return;
    current = read();
    listener();
  };
  listeners.add(listener);
  window.addEventListener("storage", onStorage); // changed in another tab
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export const useConsent = (): Consent => useSyncExternalStore(subscribe, () => current, () => NOTHING_YET);
