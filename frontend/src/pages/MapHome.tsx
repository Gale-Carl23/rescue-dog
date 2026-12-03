import type { Map as LeafletMap } from "leaflet";
import { useEffect, useState } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMapEvents } from "react-leaflet";
import { Link } from "react-router";
import { useReports } from "../api/reports";
import type { Urgency } from "../api/types";
import { ArrowRight, LocateFixed, MapPinOff } from "lucide-react";
import {
  CaseTag,
  EmptyState,
  ReportCard,
  Spinner,
  StatusBadge,
  UrgencyBadge,
  UrgencyDot,
  linkClass,
  pinStateFor,
  urgencyPin,
} from "../components/ui";
import { DEFAULT_VIEW, TILE_ATTRIBUTION, TILE_URL, URGENCIES, conditionLabel } from "../lib/labels";

// Rescued dogs leave the map once an admin has checked the rescuer's photo.
const STATUS_FILTERS = [
  { key: "open", label: "Needs a rescuer", value: "open" },
  { key: "active", label: "All active", value: "open,claimed,en_route,rescue_pending" },
];

function bboxOf(map: LeafletMap) {
  const b = map.getBounds();
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((n) => n.toFixed(5)).join(",");
}

function ViewportWatcher({ onChange }: { onChange: (bbox: string) => void }) {
  const map = useMapEvents({ moveend: () => onChange(bboxOf(map)) });
  // The map's first 'load' fires before this listener exists, so read the first viewport here.
  useEffect(() => onChange(bboxOf(map)), [map, onChange]);
  return null;
}

export default function MapHome() {
  const [map, setMap] = useState<LeafletMap | null>(null);
  const [bbox, setBbox] = useState<string>();
  const [statusKey, setStatusKey] = useState("active");
  const [urgency, setUrgency] = useState<Urgency[]>([]);
  const [geoError, setGeoError] = useState("");

  const status = STATUS_FILTERS.find((f) => f.key === statusKey)!.value;
  const { data, isFetching, isError } = useReports(
    { bbox, status, urgency: urgency.join(",") || undefined },
    !!bbox,
  );
  const reports = data?.results ?? [];

  const locate = () => {
    setGeoError("");
    if (!navigator.geolocation) return setGeoError("Your browser can't share location.");
    navigator.geolocation.getCurrentPosition(
      (pos) => map?.flyTo([pos.coords.latitude, pos.coords.longitude], 14),
      () => setGeoError("Couldn't get your location. Allow location access and try again."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };

  const toggleUrgency = (u: Urgency) =>
    setUrgency((cur) => (cur.includes(u) ? cur.filter((x) => x !== u) : [...cur, u]));

  return (
    <div className="flex flex-1 flex-col lg:flex-row">
      <section className="relative h-[52vh] lg:order-2 lg:h-auto lg:flex-1">
        <MapContainer center={DEFAULT_VIEW.center} zoom={DEFAULT_VIEW.zoom} className="h-full w-full" ref={setMap}>
          <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
          <ViewportWatcher onChange={setBbox} />
          {reports.map((r) => (
            <Marker
              key={r.id}
              position={[Number(r.latitude), Number(r.longitude)]}
              icon={urgencyPin(r.urgency, pinStateFor(r.status))}
            >
              <Popup>
                <div className="w-52 space-y-2">
                  {r.thumbnail && <img src={r.thumbnail} alt="" className="photo h-28 w-full rounded-lg object-cover" />}
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="!m-0 text-sm font-semibold text-ink">{conditionLabel(r.condition)} dog</p>
                    <CaseTag id={r.id} />
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <UrgencyBadge urgency={r.urgency} />
                    <StatusBadge status={r.status} />
                  </div>
                  <Link to={`/reports/${r.id}`} className={`${linkClass} inline-flex items-center gap-1 text-sm`}>
                    Open case <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                  </Link>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>

        <MapLegend />
        <button
          onClick={locate}
          className="absolute right-3 bottom-7 z-[500] inline-flex h-10 items-center gap-2 rounded-full bg-card pr-4 pl-3 text-sm font-semibold text-ink shadow-float transition-transform hover:bg-inset active:scale-[0.97]"
        >
          <LocateFixed className="h-4 w-4 text-brand-600" aria-hidden />
          Near me
        </button>
        {isFetching && (
          <span className="absolute top-3 left-1/2 z-[500] inline-flex -translate-x-1/2 items-center gap-2 rounded-full bg-card px-3 py-1.5 text-xs font-medium text-ink-2 shadow-float">
            <Spinner className="h-3.5 w-3.5" /> Updating
          </span>
        )}
      </section>

      <aside className="flex flex-col gap-4 p-4 lg:order-1 lg:h-[calc(100vh-57px)] lg:w-[25rem] lg:overflow-y-auto lg:border-r lg:border-line lg:bg-paper">
        <div className="flex items-end justify-between gap-3">
          <div>
            <p className="text-xs font-medium tracking-wide text-ink-3 uppercase">In this area</p>
            <p className="text-[1.75rem] leading-none font-semibold tabular-nums">
              {data ? data.count : "–"}
              <span className="ml-2 text-sm font-medium tracking-normal text-ink-3">
                {data?.count === 1 ? "dog" : "dogs"} {statusKey === "open" ? "waiting for a rescuer" : "being helped or waiting"}
              </span>
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 rounded-lg bg-ink/[0.05] p-1" role="group" aria-label="Which reports">
          {STATUS_FILTERS.map((f) => (
            <button
              key={f.key}
              onClick={() => setStatusKey(f.key)}
              aria-pressed={statusKey === f.key}
              className={`h-9 rounded-md text-sm font-medium transition-[background-color,box-shadow,color] ${
                statusKey === f.key ? "bg-card text-ink shadow-card" : "text-ink-3 hover:text-ink"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by urgency">
          {URGENCIES.map((u) => (
            <Chip key={u.value} active={urgency.includes(u.value)} onClick={() => toggleUrgency(u.value)}>
              <UrgencyDot urgency={u.value} />
              {u.label}
            </Chip>
          ))}
        </div>

        {geoError && <p className="text-sm text-critical">{geoError}</p>}
        {isError && <p className="text-sm text-critical">Couldn't load reports. Is the API running?</p>}
        {data?.next && <p className="text-xs text-ink-3">Showing the first 50. Zoom in to see more.</p>}

        <div className="space-y-2">
          {reports.map((r) => (
            <ReportCard key={r.id} report={r} />
          ))}
        </div>
        {!data && !isError && (
          <p className="flex items-center gap-2 text-sm text-ink-3">
            <Spinner /> Loading reports…
          </p>
        )}
        {data && reports.length === 0 && (
          <EmptyState icon={MapPinOff} title="No dogs reported here">
            Move or zoom out the map, or{" "}
            <Link to="/report/new" className={linkClass}>
              report a dog
            </Link>
            .
          </EmptyState>
        )}
      </aside>
    </div>
  );
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={active}
      className={`inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium transition-colors ${
        active ? "bg-ink text-white" : "bg-card text-ink-2 ring-1 ring-line ring-inset hover:text-ink hover:ring-line-strong"
      }`}
    >
      {children}
    </button>
  );
}

const PIN_GLYPH = {
  open: (
    <svg viewBox="0 0 28 36" className="h-4 w-3.5" aria-hidden>
      <path d="M14 1.5C7.1 1.5 1.5 6.9 1.5 13.6c0 8.9 12.5 20.7 12.5 20.7s12.5-11.8 12.5-20.7C26.5 6.9 20.9 1.5 14 1.5z" fill="#1f1b16" />
      <circle cx="14" cy="13.6" r="6" fill="#fff" />
    </svg>
  ),
  taken: (
    <svg viewBox="0 0 28 36" className="h-4 w-3.5" aria-hidden>
      <path d="M14 1.5C7.1 1.5 1.5 6.9 1.5 13.6c0 8.9 12.5 20.7 12.5 20.7s12.5-11.8 12.5-20.7C26.5 6.9 20.9 1.5 14 1.5z" fill="#fff" stroke="#1f1b16" strokeWidth="3" />
    </svg>
  ),
  pending: (
    <svg viewBox="0 0 28 36" className="h-4 w-3.5" aria-hidden>
      <path d="M14 1.5C7.1 1.5 1.5 6.9 1.5 13.6c0 8.9 12.5 20.7 12.5 20.7s12.5-11.8 12.5-20.7C26.5 6.9 20.9 1.5 14 1.5z" fill="#fff" stroke="#1f1b16" strokeWidth="3" />
      <path d="M9.8 13.6l3 3 5.4-5.6" fill="none" stroke="#1f1b16" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
};

/** How to read the pins. Colour = urgency; fill = whether a rescuer has it. */
function MapLegend() {
  return (
    <div className="pointer-events-none absolute bottom-7 left-3 z-[500] hidden space-y-1 rounded-lg bg-card/95 px-3 py-2 text-xs text-ink-2 shadow-float sm:block">
      <p className="flex items-center gap-2">{PIN_GLYPH.open} Needs a rescuer</p>
      <p className="flex items-center gap-2">{PIN_GLYPH.taken} Rescuer on it</p>
      <p className="flex items-center gap-2">{PIN_GLYPH.pending} Rescue being checked</p>
    </div>
  );
}
