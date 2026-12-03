import L from "leaflet";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";
import type { ReportListItem, ReportStatus, Urgency } from "../api/types";
import { STATUS_LABEL, STATUS_STYLE, URGENCY_STYLE, conditionLabel, timeAgo, urgencyLabel } from "../lib/labels";

export function UrgencyBadge({ urgency }: { urgency: Urgency }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${URGENCY_STYLE[urgency]}`}>
      {urgencyLabel(urgency)}
    </span>
  );
}

export function StatusBadge({ status }: { status: ReportStatus }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLE[status]}`}>
      {STATUS_LABEL[status]}
    </span>
  );
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const styles = {
    primary: "bg-brand-600 text-white hover:bg-brand-700 disabled:bg-brand-600/50",
    secondary: "bg-white text-stone-800 ring-1 ring-inset ring-stone-300 hover:bg-stone-50 disabled:opacity-50",
    danger: "bg-white text-red-700 ring-1 ring-inset ring-red-300 hover:bg-red-50 disabled:opacity-50",
  }[variant];
  return (
    <button
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold transition-colors disabled:cursor-not-allowed ${styles} ${className}`}
      {...props}
    />
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800 ring-1 ring-inset ring-red-200">
      {children}
    </p>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-stone-800">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-stone-500">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "block w-full min-h-11 rounded-lg border-0 bg-white px-3 py-2 text-base ring-1 ring-inset ring-stone-300 placeholder:text-stone-400 focus:ring-2 focus:ring-brand-600 sm:text-sm";

export function ReportCard({ report }: { report: ReportListItem }) {
  return (
    <Link
      to={`/reports/${report.id}`}
      className="flex gap-3 rounded-xl bg-white p-3 ring-1 ring-stone-200 transition hover:ring-brand-500"
    >
      {report.thumbnail ? (
        <img src={report.thumbnail} alt="" className="h-20 w-20 flex-none rounded-lg object-cover" />
      ) : (
        <div className="h-20 w-20 flex-none rounded-lg bg-stone-200" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <UrgencyBadge urgency={report.urgency} />
          <StatusBadge status={report.status} />
        </div>
        <p className="mt-1 text-sm font-semibold">
          {conditionLabel(report.condition)} dog
          {report.distance_km != null && (
            <span className="font-normal text-stone-500"> · {report.distance_km} km away</span>
          )}
        </p>
        <p className="line-clamp-2 text-sm text-stone-600">{report.description}</p>
        <p className="mt-0.5 text-xs text-stone-500">{timeAgo(report.created_at)}</p>
      </div>
    </Link>
  );
}

/** Coloured circle pin, so we don't depend on Leaflet's default marker image files. */
export function urgencyPin(urgency: Urgency | "new", taken = false) {
  return L.divIcon({
    className: "",
    html: `<div class="pin pin-${urgency}${taken ? " pin-taken" : ""}"></div>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
    popupAnchor: [0, -12],
  });
}
