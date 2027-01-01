function randomKey(): string {
  // crypto.randomUUID is missing on http:// addresses other than localhost
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Idempotency keys for one form. Sending the same content again (after a timeout, or a second click)
 * repeats the key, so the server does the work only once. Call done() after a success: from then on
 * the same content means a new request.
 */
export function onceKeys() {
  let last: { content: string; key: string } | null = null;
  return {
    headers(content: string) {
      if (last?.content !== content) last = { content, key: randomKey() };
      return { "Idempotency-Key": last.key };
    },
    done() {
      last = null;
    },
  };
}
