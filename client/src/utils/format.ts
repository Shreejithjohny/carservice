/** Rupees without the sign: 1,999 for whole amounts, 199.90 when there are paise. */
export function amount(value: number | string) {
  const n = Number(value);
  return n.toLocaleString("en-IN", Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
