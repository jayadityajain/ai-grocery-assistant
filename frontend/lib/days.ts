/** Days come from the server as "2026-12-23". They are read as local dates, never as UTC. */
export function toDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}
const name = (iso: string, weekday: "long" | "short") => toDate(iso).toLocaleDateString("en-GB", { weekday });

export const DAY_KEYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"] as const;
export const dayKey = (iso: string) => DAY_KEYS[toDate(iso).getDay()];
export const longDay = (iso: string) => name(iso, "long");
export const shortDate = (iso: string) => toDate(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
export const daysBetween = (from: string, to: string) => Math.round((toDate(to).getTime() - toDate(from).getTime()) / 86_400_000);

/** "today", "tomorrow", "Friday", "Friday 2 Jan" */
export function sayDay(iso: string, today: string): string {
  const n = daysBetween(today, iso);
  if (n === 0) return "today";
  if (n === 1) return "tomorrow";
  if (n === -1) return "yesterday";
  return n > 1 && n < 7 ? longDay(iso) : `${longDay(iso)} ${shortDate(iso)}`;
}

/** How long something keeps. A guess is always worded as one. */
export function keeps(days: number, guess: boolean): string {
  if (days < 0) return guess ? "probably past its best" : `date passed ${-days === 1 ? "yesterday" : `${-days} days ago`}`;
  if (days === 0) return guess ? "use about now" : "use today";
  if (days > 60) return guess ? "keeps for months" : `${Math.round(days / 30)} months left`;
  return `${guess ? "about " : ""}${days} ${days === 1 ? "day" : "days"} left`;
}
