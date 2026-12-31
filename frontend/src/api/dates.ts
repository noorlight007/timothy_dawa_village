/** Helpers for the API's plain YYYY-MM-DD dates. UTC keeps them free of timezone shifts. */
export function shortDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString([], {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

export function addDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** First and last day of a month given as YYYY-MM. */
export function monthRange(month: string): { start: string; end: string } {
  const start = `${month}-01`;
  const [year, monthNumber] = month.split("-").map(Number);
  return { start, end: new Date(Date.UTC(year, monthNumber, 0)).toISOString().slice(0, 10) };
}

export function shiftMonth(month: string, by: number): string {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Date(Date.UTC(year, monthNumber - 1 + by, 1)).toISOString().slice(0, 7);
}
