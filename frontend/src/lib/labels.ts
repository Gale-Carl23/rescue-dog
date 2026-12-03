import type { Condition, ReportStatus, Urgency } from "../api/types";

export const CONDITIONS: { value: Condition; label: string }[] = [
  { value: "injured", label: "Injured" },
  { value: "sick", label: "Sick" },
  { value: "trapped", label: "Trapped" },
  { value: "abandoned", label: "Abandoned" },
  { value: "stray", label: "Stray" },
  { value: "puppy_litter", label: "Puppy / litter" },
  { value: "aggressive", label: "Aggressive / scared" },
  { value: "other", label: "Other" },
];

export const URGENCIES: { value: Urgency; label: string; hint: string }[] = [
  { value: "critical", label: "Critical", hint: "Life in danger right now" },
  { value: "high", label: "High", hint: "Hurt or in danger, needs help today" },
  { value: "medium", label: "Medium", hint: "Needs help in the next few days" },
  { value: "low", label: "Low", hint: "Healthy stray, not in danger" },
];

export const STATUS_LABEL: Record<ReportStatus, string> = {
  open: "Needs a rescuer",
  claimed: "Rescuer assigned",
  en_route: "Rescuer on the way",
  rescue_pending: "Rescued, awaiting check",
  rescued: "Rescued",
  not_found: "Not found",
  duplicate: "Duplicate",
  closed: "Closed",
};

export const conditionLabel = (c: Condition) => CONDITIONS.find((x) => x.value === c)?.label ?? c;
export const urgencyLabel = (u: Urgency) => URGENCIES.find((x) => x.value === u)?.label ?? u;

export const URGENCY_STYLE: Record<Urgency, string> = {
  critical: "bg-red-600 text-white",
  high: "bg-orange-600 text-white",
  medium: "bg-amber-500 text-stone-950",
  low: "bg-stone-500 text-white",
};

export const STATUS_STYLE: Record<ReportStatus, string> = {
  open: "bg-red-50 text-red-800 ring-red-200",
  claimed: "bg-blue-50 text-blue-800 ring-blue-200",
  en_route: "bg-blue-50 text-blue-800 ring-blue-200",
  rescue_pending: "bg-amber-50 text-amber-900 ring-amber-300",
  rescued: "bg-green-50 text-green-800 ring-green-200",
  not_found: "bg-stone-100 text-stone-700 ring-stone-200",
  duplicate: "bg-stone-100 text-stone-700 ring-stone-200",
  closed: "bg-stone-100 text-stone-700 ring-stone-200",
};

export function timeAgo(iso: string): string {
  const seconds = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  const fmt = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  for (const [unit, size] of units) {
    if (seconds >= size) return fmt.format(-Math.floor(seconds / size), unit);
  }
  return "just now";
}

const [lat, lng, zoom] = (import.meta.env.VITE_DEFAULT_MAP_VIEW ?? "14.5995,120.9842,12").split(",").map(Number);
export const DEFAULT_VIEW = { center: [lat, lng] as [number, number], zoom };
export const TILE_URL = import.meta.env.VITE_TILE_URL ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
export const TILE_ATTRIBUTION = import.meta.env.VITE_TILE_ATTRIBUTION ?? "&copy; OpenStreetMap contributors";
