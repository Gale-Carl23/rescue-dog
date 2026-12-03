import type { Map as LeafletMap } from "leaflet";
import { useEffect, useState } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMapEvents } from "react-leaflet";
import { Link } from "react-router";
import { useReports } from "../api/reports";
import type { Urgency } from "../api/types";
import { ReportCard, StatusBadge, UrgencyBadge, urgencyPin } from "../components/ui";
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
      <section className="relative h-[55vh] lg:order-2 lg:h-auto lg:flex-1">
        <MapContainer
          center={DEFAULT_VIEW.center}
          zoom={DEFAULT_VIEW.zoom}
          className="h-full w-full"
          ref={setMap}
        >
          <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
          <ViewportWatcher onChange={setBbox} />
          {reports.map((r) => (
            <Marker
              key={r.id}
              position={[Number(r.latitude), Number(r.longitude)]}
              icon={urgencyPin(r.urgency, r.status !== "open")}
            >
              <Popup>
                <div className="w-48 space-y-1">
                  {r.thumbnail && <img src={r.thumbnail} alt="" className="h-28 w-full rounded object-cover" />}
                  <div className="flex flex-wrap gap-1">
                    <UrgencyBadge urgency={r.urgency} />
                    <StatusBadge status={r.status} />
                  </div>
                  <p className="!m-0 font-semibold">{conditionLabel(r.condition)} dog</p>
                  <Link to={`/reports/${r.id}`} className="font-semibold text-brand-700">
                    View details →
                  </Link>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>
        <button
          onClick={locate}
          className="absolute right-3 bottom-6 z-[500] rounded-full bg-white px-4 py-2 text-sm font-semibold shadow-md ring-1 ring-stone-300 hover:bg-stone-50"
        >
          ◎ Near me
        </button>
        {isFetching && (
          <span className="absolute top-3 left-1/2 z-[500] -translate-x-1/2 rounded-full bg-white px-3 py-1 text-xs shadow">
            Loading…
          </span>
        )}
      </section>

      <aside className="flex flex-col gap-3 p-4 lg:order-1 lg:h-[calc(100vh-57px)] lg:w-96 lg:overflow-y-auto lg:border-r lg:border-stone-200">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_FILTERS.map((f) => (
            <Chip key={f.key} active={statusKey === f.key} onClick={() => setStatusKey(f.key)}>
              {f.label}
            </Chip>
          ))}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {URGENCIES.map((u) => (
            <Chip key={u.value} active={urgency.includes(u.value)} onClick={() => toggleUrgency(u.value)}>
              <span className={`pin pin-${u.value} !h-3 !w-3 !border-0`} /> {u.label}
            </Chip>
          ))}
        </div>
        {geoError && <p className="text-sm text-red-700">{geoError}</p>}
        {isError && <p className="text-sm text-red-700">Couldn't load reports. Is the API running?</p>}
        <p className="text-sm text-stone-600">
          {data ? `${data.count} report${data.count === 1 ? "" : "s"} in this area` : "Loading reports…"}
          {data?.next && " (showing the first 50; zoom in to see more)"}
        </p>
        {reports.map((r) => (
          <ReportCard key={r.id} report={r} />
        ))}
        {data && reports.length === 0 && (
          <div className="rounded-xl border border-dashed border-stone-300 p-6 text-center text-sm text-stone-600">
            No reports here. Move the map, or{" "}
            <Link to="/report/new" className="font-semibold text-brand-700">
              report a dog
            </Link>
            .
          </div>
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
      className={`inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-sm ring-1 ring-inset ${
        active ? "bg-stone-900 text-white ring-stone-900" : "bg-white text-stone-700 ring-stone-300 hover:bg-stone-50"
      }`}
    >
      {children}
    </button>
  );
}
