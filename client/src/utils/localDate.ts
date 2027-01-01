/** Today's calendar date plus some days, as YYYY-MM-DD, where the visitor is. (toISOString would give
 *  the UTC date, which in India is still yesterday until 5:30 in the morning.) */
export function localDate(offsetDays = 0, now = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offsetDays);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
