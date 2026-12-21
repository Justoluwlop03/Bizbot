export const naira = (n: number | null | undefined) =>
  n === null || n === undefined || Number.isNaN(n) ? "—" : `₦${Math.round(n).toLocaleString("en-NG")}`;

export const compactNaira = (n: number) => {
  if (Math.abs(n) >= 1_000_000) return `₦${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}m`;
  if (Math.abs(n) >= 1_000) return `₦${Math.round(n / 1_000)}k`;
  return `₦${n}`;
};

export function timeAgo(iso?: string | null) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  if (s < 604800) return `${Math.round(s / 86400)}d ago`;
  return new Date(iso).toLocaleDateString("en-NG", { day: "numeric", month: "short" });
}

export const fmtDate = (iso?: string | null, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }) =>
  iso ? new Date(iso).toLocaleDateString("en-NG", opts) : "—";

export const fmtDateTime = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("en-NG", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const STAGE_COLORS: Record<string, string> = {
  new: "bg-sky-400/15 text-sky-300 ring-sky-400/30",
  browsing: "bg-indigo-400/15 text-indigo-300 ring-indigo-400/30",
  interested: "bg-gold-400/15 text-gold-200 ring-gold-400/30",
  negotiating: "bg-orange-400/15 text-orange-300 ring-orange-400/30",
  ordered: "bg-violet-400/15 text-violet-300 ring-violet-400/30",
  paid: "bg-emerald-400/15 text-emerald-300 ring-emerald-400/30",
  completed: "bg-teal-400/15 text-teal-300 ring-teal-400/30",
  lost: "bg-white/5 text-white/40 ring-white/10",
};

export const ORDER_COLORS: Record<string, string> = {
  pending: "bg-amber-400/15 text-amber-300 ring-amber-400/30",
  awaiting_payment: "bg-orange-400/15 text-orange-300 ring-orange-400/30",
  paid: "bg-emerald-400/15 text-emerald-300 ring-emerald-400/30",
  ready: "bg-sky-400/15 text-sky-300 ring-sky-400/30",
  delivered: "bg-violet-400/15 text-violet-300 ring-violet-400/30",
  completed: "bg-teal-400/15 text-teal-300 ring-teal-400/30",
  cancelled: "bg-white/5 text-white/40 ring-white/10",
};
