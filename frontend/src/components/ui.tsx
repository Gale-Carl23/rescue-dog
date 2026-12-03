import L from "leaflet";
import {
  Archive,
  BadgeCheck,
  CircleAlert,
  Clock,
  Copy,
  Hourglass,
  LoaderCircle,
  MapPin,
  Navigation,
  SearchX,
  TriangleAlert,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";
import type { ReportListItem, ReportStatus, Urgency } from "../api/types";
import { STATUS_LABEL, STATUS_STYLE, conditionLabel, timeAgo, urgencyLabel } from "../lib/labels";

/* ------------------------------------------------------------------ brand */

/** App mark: a location pin carrying a paw print, on a teal tile. */
export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#0e6f66" />
      <path
        d="M16 5.5c-4.7 0-8.5 3.7-8.5 8.3 0 5.9 7.3 12.1 7.9 12.6a.9.9 0 0 0 1.2 0c.6-.5 7.9-6.7 7.9-12.6 0-4.6-3.8-8.3-8.5-8.3z"
        fill="#fff"
      />
      <g fill="#0e6f66">
        <ellipse cx="16" cy="16.1" rx="2.7" ry="2.15" />
        <circle cx="12.7" cy="13.2" r="1.2" />
        <circle cx="14.95" cy="11.3" r="1.25" />
        <circle cx="17.05" cy="11.3" r="1.25" />
        <circle cx="19.3" cy="13.2" r="1.2" />
      </g>
    </svg>
  );
}

/** Short, stable case number shown like a shelter intake tag. */
export const caseNo = (id: string) => `#${id.replace(/-/g, "").slice(0, 6).toUpperCase()}`;

export function CaseTag({ id, className = "" }: { id: string; className?: string }) {
  return <span className={`font-mono text-xs tracking-wide text-ink-3 tabular-nums ${className}`}>{caseNo(id)}</span>;
}

/* ------------------------------------------------------------------ badges */

const URGENCY_DOT: Record<Urgency, string> = {
  critical: "bg-critical",
  high: "bg-high",
  medium: "bg-medium",
  low: "bg-low",
};

/** Only "critical" shouts (solid red). The others are a quiet triage dot, so the eye goes to emergencies first. */
export function UrgencyBadge({ urgency }: { urgency: Urgency }) {
  if (urgency === "critical")
    return (
      <span className="inline-flex h-6 items-center gap-1 rounded-md bg-critical px-2 text-xs font-semibold text-white">
        <TriangleAlert className="h-3.5 w-3.5" strokeWidth={2.25} aria-hidden />
        Critical
      </span>
    );
  return (
    <span className="inline-flex h-6 items-center gap-1.5 rounded-md bg-card px-2 text-xs font-medium text-ink-2 ring-1 ring-line ring-inset">
      <UrgencyDot urgency={urgency} />
      {urgencyLabel(urgency)}
    </span>
  );
}

export function UrgencyDot({ urgency, className = "h-2 w-2" }: { urgency: Urgency; className?: string }) {
  return <span className={`inline-block flex-none rounded-full ${URGENCY_DOT[urgency]} ${className}`} aria-hidden />;
}

export const URGENCY_RAIL: Record<Urgency, string> = URGENCY_DOT;

export const STATUS_ICON: Record<ReportStatus, LucideIcon> = {
  open: CircleAlert,
  claimed: UserCheck,
  en_route: Navigation,
  rescue_pending: Hourglass,
  rescued: BadgeCheck,
  not_found: SearchX,
  duplicate: Copy,
  closed: Archive,
};

export function StatusBadge({ status }: { status: ReportStatus }) {
  const Icon = STATUS_ICON[status];
  return (
    <span className={`inline-flex h-6 items-center gap-1 rounded-md px-2 text-xs font-medium ${STATUS_STYLE[status]}`}>
      <Icon className="h-3.5 w-3.5" strokeWidth={2} aria-hidden />
      {STATUS_LABEL[status]}
    </span>
  );
}

/* ------------------------------------------------------------------ buttons */

type Variant = "primary" | "secondary" | "danger" | "ghost";
type Size = "md" | "sm";

const BUTTON_VARIANT: Record<Variant, string> = {
  primary: "bg-brand-600 text-white shadow-[0_1px_2px_rgb(11_90_83/0.3)] hover:bg-brand-700 disabled:bg-brand-600/50",
  secondary: "bg-card text-ink ring-1 ring-line-strong ring-inset hover:bg-inset disabled:opacity-50",
  danger: "bg-card text-critical ring-1 ring-critical/30 ring-inset hover:bg-critical/5 disabled:opacity-50",
  ghost: "text-ink-2 hover:bg-ink/5 hover:text-ink disabled:opacity-50",
};

const BUTTON_SIZE: Record<Size, string> = {
  md: "min-h-11 px-4 text-sm",
  sm: "min-h-9 px-3 text-sm",
};

/** Shared by <Button> and links styled as buttons. */
export const buttonClass = (variant: Variant = "primary", size: Size = "md") =>
  `inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-[background-color,transform,box-shadow] duration-150 ease-out-quint active:scale-[0.98] disabled:cursor-not-allowed disabled:active:scale-100 [&_svg]:h-4 [&_svg]:w-4 [&_svg]:flex-none ${BUTTON_VARIANT[variant]} ${BUTTON_SIZE[size]}`;

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return <button className={`${buttonClass(variant, size)} ${className}`} {...props} />;
}

export function Spinner({ className = "h-4 w-4" }: { className?: string }) {
  return <LoaderCircle className={`animate-spin ${className}`} aria-hidden />;
}

/* ------------------------------------------------------------------ forms & states */

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="flex gap-2 rounded-lg bg-critical/5 px-3 py-2.5 text-sm text-[#8f1d15] ring-1 ring-critical/20 ring-inset">
      <CircleAlert className="mt-0.5 h-4 w-4 flex-none" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-ink">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-xs text-ink-3">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "block w-full min-h-11 rounded-lg border-0 bg-inset px-3 py-2 text-base text-ink ring-1 ring-line-strong ring-inset transition-shadow placeholder:text-ink-4 focus:bg-card focus:ring-2 focus:ring-brand-600 focus:outline-none sm:text-sm";

export function EmptyState({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed border-line-strong px-6 py-10 text-center">
      <span className="mb-3 grid h-11 w-11 place-items-center rounded-full bg-card text-ink-3 shadow-card">
        <Icon className="h-5 w-5" aria-hidden />
      </span>
      <p className="font-semibold text-ink">{title}</p>
      {children && <div className="mt-1 max-w-xs text-sm text-ink-3">{children}</div>}
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[1.75rem] leading-tight font-semibold">{title}</h1>
        {description && <p className="mt-1 max-w-prose text-sm text-ink-3">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

export const linkClass = "font-semibold text-brand-700 underline-offset-2 hover:underline";

/* ------------------------------------------------------------------ report card */

export function ReportCard({ report }: { report: ReportListItem }) {
  return (
    <Link
      to={`/reports/${report.id}`}
      className="group relative flex gap-3 overflow-hidden rounded-xl bg-card p-3 pl-4 shadow-card transition-shadow hover:shadow-float"
    >
      <span className={`absolute inset-y-0 left-0 w-1 ${URGENCY_RAIL[report.urgency]}`} aria-hidden />
      {report.thumbnail ? (
        <img src={report.thumbnail} alt="" className="photo h-[4.5rem] w-[4.5rem] flex-none rounded-lg object-cover" />
      ) : (
        <div className="grid h-[4.5rem] w-[4.5rem] flex-none place-items-center rounded-lg bg-inset text-ink-4">
          <MapPin className="h-5 w-5" aria-hidden />
        </div>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <p className="truncate text-[0.9375rem] font-semibold text-ink group-hover:text-brand-700">
            {conditionLabel(report.condition)} dog
          </p>
          <CaseTag id={report.id} className="flex-none" />
        </div>
        <p className="mt-0.5 line-clamp-2 text-sm text-ink-2">{report.description}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
          <UrgencyBadge urgency={report.urgency} />
          <StatusBadge status={report.status} />
          <span className="inline-flex items-center gap-1 text-xs text-ink-3">
            <Clock className="h-3.5 w-3.5" aria-hidden />
            {timeAgo(report.created_at)}
          </span>
          {report.distance_km != null && (
            <span className="inline-flex items-center gap-1 text-xs text-ink-3 tabular-nums">
              <MapPin className="h-3.5 w-3.5" aria-hidden />
              {report.distance_km} km
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}

/* ------------------------------------------------------------------ map pins */

const PIN_COLOR: Record<Urgency | "new", string> = {
  critical: "#c8291e",
  high: "#df6410",
  medium: "#c98e05",
  low: "#78716c",
  new: "#0e6f66",
};

const PIN_SHAPE =
  "M14 1.5C7.1 1.5 1.5 6.9 1.5 13.6c0 8.9 11.4 19.6 11.9 20.1a.9.9 0 0 0 1.2 0c.5-.5 11.9-11.2 11.9-20.1C26.5 6.9 20.9 1.5 14 1.5z";
const PAW = (fill: string) =>
  `<g fill="${fill}"><ellipse cx="14" cy="15.3" rx="2.6" ry="2.05"/><circle cx="10.9" cy="12.6" r="1.1"/>` +
  `<circle cx="13" cy="10.85" r="1.15"/><circle cx="15" cy="10.85" r="1.15"/><circle cx="17.1" cy="12.6" r="1.1"/></g>`;
const CHECK = (stroke: string) =>
  `<path d="M10.6 13.6l2.4 2.4 4.4-4.6" fill="none" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>`;

/**
 * Teardrop pin with a paw, coloured by urgency (inline SVG, no image files).
 * - "open": solid, needs a rescuer
 * - "taken": outlined, a rescuer is on it
 * - "pending": outlined with a check, rescue waiting for an admin
 */
export function urgencyPin(urgency: Urgency | "new", state: "open" | "taken" | "pending" = "open") {
  const color = PIN_COLOR[urgency];
  const solid = state === "open";
  const svg =
    `<svg class="map-pin" width="28" height="36" viewBox="0 0 28 36" xmlns="http://www.w3.org/2000/svg">` +
    `<path d="${PIN_SHAPE}" fill="${solid ? color : "#fff"}" stroke="${solid ? "#fff" : color}" stroke-width="${solid ? 1.5 : 2.5}"/>` +
    (solid ? `<circle cx="14" cy="13.6" r="7.2" fill="#fff"/>${PAW(color)}` : state === "pending" ? CHECK(color) : PAW(color)) +
    `</svg>`;
  return L.divIcon({
    className: "",
    html: svg,
    iconSize: [28, 36],
    iconAnchor: [14, 35],
    popupAnchor: [0, -32],
  });
}

export function pinStateFor(status: ReportStatus): "open" | "taken" | "pending" {
  if (status === "open") return "open";
  return status === "rescue_pending" ? "pending" : "taken";
}
