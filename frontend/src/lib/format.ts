export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const STATUSES = [
  "Not Reviewed", "Reviewed", "To Approach", "Drafted", "Message Sent", "Replied",
  "Follow-up Due", "In Discussion", "Referral Opportunity", "Closed", "Not Relevant",
];

export const STATUS_STYLE: Record<string, string> = {
  "Not Reviewed": "bg-stone-500/10 text-stone-600 dark:text-stone-400",
  "Reviewed": "bg-sky-700/10 text-sky-800 dark:text-sky-400",
  "To Approach": "bg-amber-600/10 text-amber-800 dark:text-amber-400",
  "Drafted": "bg-orange-700/10 text-orange-800 dark:text-orange-400",
  "Message Sent": "bg-sky-700/10 text-sky-800 dark:text-sky-400",
  "Replied": "bg-emerald-700/10 text-emerald-800 dark:text-emerald-400",
  "Follow-up Due": "bg-red-700/10 text-red-800 dark:text-red-400",
  "In Discussion": "bg-teal-700/10 text-teal-800 dark:text-teal-400",
  "Referral Opportunity": "bg-green-800/10 text-green-900 dark:text-green-400",
  "Closed": "bg-stone-500/10 text-stone-500",
  "Not Relevant": "bg-stone-500/10 text-stone-400",
};

function parse(s: string) {
  return s.length === 10 ? new Date(`${s}T00:00:00`) : new Date(s.endsWith("Z") ? s : `${s}Z`);
}

export function fmtDate(s: string | null) {
  return s ? parse(s).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "—";
}

export function fmtShort(s: string) {
  return parse(s).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function fmtDateTime(s: string | null) {
  return s
    ? parse(s).toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" })
    : "—";
}

export const JSON_HEADERS = { "Content-Type": "application/json" };

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${path}`, init);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((j as { detail?: string }).detail ?? `Request failed (${r.status})`);
  return j as T;
}
