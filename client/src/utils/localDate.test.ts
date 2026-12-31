import { expect, it } from "vitest";
import { localDate } from "./localDate";

it("gives the visitor's own calendar date", () => {
  expect(localDate(0, new Date(2026, 11, 31, 1, 0))).toBe("2026-12-31"); // still the 30th in UTC when it is 1 am in India
  expect(localDate(1, new Date(2026, 11, 31, 23, 59))).toBe("2027-01-01");
});
