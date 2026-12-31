import { expect, it } from "vitest";
import { onceKeys } from "./once";

it("repeats the key only for the same content that has not succeeded yet", () => {
  const once = onceKeys();
  const first = once.headers("a")["Idempotency-Key"];
  expect(first).toMatch(/^[0-9a-f]{32}$/);
  expect(once.headers("a")["Idempotency-Key"]).toBe(first);
  const changed = once.headers("b")["Idempotency-Key"];
  expect(changed).not.toBe(first);
  once.done();
  expect(once.headers("b")["Idempotency-Key"]).not.toBe(changed);
});
