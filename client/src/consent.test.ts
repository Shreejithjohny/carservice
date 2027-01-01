import { describe, expect, it } from "vitest";
import { NOTHING_YET, parseConsent } from "./consent";

const now = Date.parse("2026-12-31T12:00:00Z");
const DAY = 24 * 60 * 60 * 1000;
const saved = (value: object) => parseConsent(JSON.stringify({ at: now - DAY, ...value }), now);

describe("parseConsent", () => {
  it("allows nothing until there is a valid saved choice", () => {
    for (const raw of [null, "", "yes", "{broken", "null", "[]", "{}", '{"maps":true,"decided":true}']) {
      expect(parseConsent(raw, now), String(raw)).toEqual(NOTHING_YET);
    }
  });

  it("reads a choice, and counts only a real true as a yes", () => {
    expect(saved({ maps: true, google: false, decided: true })).toEqual({ maps: true, google: false, decided: true });
    expect(saved({ maps: "true", google: 1, decided: true })).toEqual({ maps: false, google: false, decided: true });
  });

  it("asks again after a year, and ignores a date in the future", () => {
    const yes = { maps: true, google: true, decided: true };
    expect(saved({ ...yes, at: now - 364 * DAY }).decided).toBe(true);
    expect(saved({ ...yes, at: now - 366 * DAY })).toEqual(NOTHING_YET);
    expect(saved({ ...yes, at: now + DAY })).toEqual(NOTHING_YET);
  });
});
