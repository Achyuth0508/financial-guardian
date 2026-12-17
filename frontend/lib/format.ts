export const fmtMoney = (n: number, currency = "EUR") =>
  new Intl.NumberFormat("en-GB", { style: "currency", currency, maximumFractionDigits: 2 }).format(n);

export const fmtCompactMoney = (n: number, currency = "EUR") =>
  new Intl.NumberFormat("en-GB", { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 }).format(n);

export const fmtNum = (n: number) => new Intl.NumberFormat("en-GB").format(n);
export const fmtPct = (n: number | null | undefined, digits = 1) =>
  n === null || n === undefined ? "—" : `${(n * 100).toFixed(digits)}%`;

export const fmtDateTime = (iso: string) =>
  new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
export const fmtDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });

export function fmtRelative(iso: string, now = Date.now()): string {
  const s = Math.round((now - new Date(iso).getTime()) / 1000);
  const a = Math.abs(s);
  const [v, u] = a < 60 ? [a, "s"] : a < 3600 ? [Math.floor(a / 60), "m"] : a < 86400 ? [Math.floor(a / 3600), "h"] : [Math.floor(a / 86400), "d"];
  return s >= 0 ? `${v}${u} ago` : `in ${v}${u}`;
}

/** Countdown to a real deadline; negative means overdue. */
export function fmtCountdown(iso: string, now = Date.now()): { text: string; overdue: boolean; hoursLeft: number } {
  const ms = new Date(iso).getTime() - now;
  const overdue = ms < 0;
  const a = Math.abs(ms) / 1000;
  const h = Math.floor(a / 3600);
  const m = Math.floor((a % 3600) / 60);
  return { text: `${overdue ? "-" : ""}${h}h ${String(m).padStart(2, "0")}m`, overdue, hoursLeft: ms / 3.6e6 };
}

export const humanize = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export const STATUS_LABEL: Record<string, string> = {
  new: "New",
  under_investigation: "Under Investigation",
  awaiting_human_review: "Awaiting Review",
  more_information_required: "More Info Required",
  escalated: "Escalated",
  closed: "Closed",
};

export const ACTION_LABEL: Record<string, string> = {
  start_investigation: "Start investigation",
  submit_for_review: "Submit for human review",
  approve: "Approve outcome",
  request_information: "Request more information",
  escalate: "Escalate",
  resolve_escalation: "Resolve escalation",
  return_to_investigation: "Return to investigation",
  add_note: "Add note",
  assign_to_me: "Assign to me",
};

export function fmtDuration(hours: number | null): string {
  if (hours === null) return "—";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  if (hours < 48) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} d`;
}
