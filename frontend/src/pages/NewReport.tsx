import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Navigate, useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { useCreateReport } from "../api/reports";
import type { Condition, Urgency } from "../api/types";
import { ImagePlus, LocateFixed, MailWarning, MapPin, Send, X } from "lucide-react";
import {
  Button,
  EmptyState,
  ErrorNote,
  Field,
  PageHeader,
  Spinner,
  UrgencyDot,
  inputClass,
  urgencyPin,
} from "../components/ui";
import { useAuth } from "../lib/auth";
import { CONDITIONS, DEFAULT_VIEW, TILE_ATTRIBUTION, TILE_URL, URGENCIES } from "../lib/labels";

const MAX_PHOTOS = 5;
const MAX_BYTES = 8 * 1024 * 1024;

type Point = { lat: number; lng: number; accuracy?: number };

function PinPicker({ point, onPick }: { point: Point | null; onPick: (p: Point) => void }) {
  useMapEvents({ click: (e) => onPick({ lat: e.latlng.lat, lng: e.latlng.lng }) });
  if (!point) return null;
  return (
    <Marker
      position={[point.lat, point.lng]}
      draggable
      icon={urgencyPin("new")}
      eventHandlers={{
        dragend: (e) => {
          const ll = e.target.getLatLng();
          onPick({ lat: ll.lat, lng: ll.lng });
        },
      }}
    />
  );
}

function FlyTo({ point }: { point: Point | null }) {
  const map = useMap();
  useEffect(() => {
    if (point?.accuracy !== undefined) map.flyTo([point.lat, point.lng], 17);
  }, [map, point]);
  return null;
}

export default function NewReport() {
  const { user, loading } = useAuth();
  const navigate = useNavigate();
  const create = useCreateReport();

  const [photos, setPhotos] = useState<File[]>([]);
  const [point, setPoint] = useState<Point | null>(null);
  const [condition, setCondition] = useState<Condition | "">("");
  const [urgency, setUrgency] = useState<Urgency>("medium");
  const [error, setError] = useState("");
  const [locating, setLocating] = useState(false);

  const previews = usePreviews(photos);

  if (loading) return null;
  if (!user) return <Navigate to="/login?next=/report/new" replace />;

  const addPhotos = (files: FileList | null) => {
    if (!files) return;
    setError("");
    const picked = Array.from(files);
    const tooBig = picked.find((f) => f.size > MAX_BYTES);
    if (tooBig) setError(`"${tooBig.name}" is larger than 8 MB.`);
    setPhotos((cur) => [...cur, ...picked.filter((f) => f.size <= MAX_BYTES)].slice(0, MAX_PHOTOS));
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) return setError("Your browser can't share location. Tap the map instead.");
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        setPoint({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: Math.round(pos.coords.accuracy) });
      },
      () => {
        setLocating(false);
        setError("Couldn't get your location. Allow location access, or tap the map where the dog is.");
      },
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    if (photos.length === 0) return setError("Add at least one photo of the dog.");
    if (!point) return setError("Mark where the dog is on the map.");
    if (!condition) return setError("Choose the dog's condition.");

    const form = new FormData(e.currentTarget);
    form.delete("photo-input");
    photos.forEach((p) => form.append("photos", p));
    form.set("latitude", point.lat.toFixed(6));
    form.set("longitude", point.lng.toFixed(6));
    if (point.accuracy !== undefined) form.set("location_accuracy_m", String(point.accuracy));
    form.set("condition", condition);
    form.set("urgency", urgency);

    try {
      const report = await create.mutateAsync(form);
      navigate(`/reports/${report.id}`, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  if (!user.email_verified && !user.is_staff)
    return (
      <div className="mx-auto w-full max-w-md p-6">
        <EmptyState icon={MailWarning} title="Verify your email first">
          We sent a link to <b className="text-ink-2">{user.email}</b>. Verifying keeps fake reports off the map. Use
          “Resend link” at the top if you can't find it.
        </EmptyState>
      </div>
    );

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-2xl space-y-5 px-4 py-6 pb-28">
      <PageHeader
        title="Report a dog that needs help"
        description="Takes about a minute. Rescuers nearby see it on the map right away."
      />

      <Step n={1} title="Photos" hint={`Up to ${MAX_PHOTOS}. Clear photos help rescuers recognise the dog.`}>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
          {previews.map((src, i) => (
            <div key={src} className="relative">
              <img src={src} alt={`Photo ${i + 1}`} className="photo aspect-square w-full rounded-lg object-cover" />
              <button
                type="button"
                onClick={() => setPhotos((cur) => cur.filter((_, j) => j !== i))}
                className="absolute top-1.5 right-1.5 grid h-7 w-7 place-items-center rounded-full bg-ink/70 text-white backdrop-blur-sm hover:bg-ink"
                aria-label={`Remove photo ${i + 1}`}
              >
                <X className="h-4 w-4" aria-hidden />
              </button>
            </div>
          ))}
          {photos.length < MAX_PHOTOS && (
            <label className="flex aspect-square cursor-pointer flex-col items-center justify-center gap-1.5 rounded-lg border border-dashed border-line-strong bg-inset text-sm font-medium text-ink-3 transition-colors hover:border-brand-500 hover:text-brand-700">
              <ImagePlus className="h-6 w-6" aria-hidden />
              Add photo
              <input
                name="photo-input"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                multiple
                className="sr-only"
                onChange={(e) => {
                  addPhotos(e.target.files);
                  e.target.value = "";
                }}
              />
            </label>
          )}
        </div>
      </Step>

      <Step n={2} title="Where is the dog?" hint="Use your location, or tap the map. Drag the pin to adjust.">
        <Button type="button" variant="secondary" onClick={useMyLocation} disabled={locating}>
          {locating ? <Spinner /> : <LocateFixed aria-hidden className="text-brand-600" />}
          {locating ? "Getting location…" : "Use my current location"}
        </Button>
        <div className="h-72 overflow-hidden rounded-lg ring-1 ring-line">
          <MapContainer center={DEFAULT_VIEW.center} zoom={DEFAULT_VIEW.zoom} className="h-full w-full">
            <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
            <PinPicker point={point} onPick={setPoint} />
            <FlyTo point={point} />
          </MapContainer>
        </div>
        {point && (
          <p className="flex items-center gap-1.5 text-xs text-ink-3 tabular-nums">
            <MapPin className="h-3.5 w-3.5 text-brand-600" aria-hidden />
            {point.lat.toFixed(5)}, {point.lng.toFixed(5)}
            {point.accuracy !== undefined && ` · accurate to about ${point.accuracy} m`}
          </p>
        )}
        <Field label="Landmark or directions" hint="e.g. “Under the blue jeep beside the sari-sari store”">
          <input name="landmark" maxLength={300} className={inputClass} />
        </Field>
        <Field label="Address (optional)">
          <input name="address_text" maxLength={300} className={inputClass} />
        </Field>
      </Step>

      <Step n={3} title="About the dog">
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Condition</legend>
          <div className="flex flex-wrap gap-2">
            {CONDITIONS.map((c) => (
              <button
                type="button"
                key={c.value}
                aria-pressed={condition === c.value}
                onClick={() => setCondition(c.value)}
                className={`h-9 rounded-md px-3 text-sm font-medium transition-colors ${
                  condition === c.value
                    ? "bg-ink text-white"
                    : "bg-card text-ink-2 ring-1 ring-line-strong ring-inset hover:text-ink"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">How urgent is it?</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {URGENCIES.map((u) => (
              <label
                key={u.value}
                className={`flex cursor-pointer items-start gap-3 rounded-lg p-3 transition-shadow ${
                  urgency === u.value ? "bg-brand-50 ring-2 ring-brand-600" : "bg-card ring-1 ring-line-strong hover:ring-ink-4"
                }`}
              >
                <input
                  type="radio"
                  name="urgency-choice"
                  className="mt-1 accent-brand-600"
                  checked={urgency === u.value}
                  onChange={() => setUrgency(u.value)}
                />
                <span>
                  <span className="flex items-center gap-2 text-sm font-semibold">
                    <UrgencyDot urgency={u.value} className="h-2.5 w-2.5" /> {u.label}
                  </span>
                  <span className="text-sm text-ink-3">{u.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Size">
            <select name="dog_size" className={inputClass} defaultValue="">
              <option value="">Not sure</option>
              <option value="small">Small</option>
              <option value="medium">Medium</option>
              <option value="large">Large</option>
            </select>
          </Field>
          <Field label="Colour / markings">
            <input name="color_markings" maxLength={200} placeholder="Brown, white chest, red collar" className={inputClass} />
          </Field>
        </div>
        <Field label="Description" hint="What's wrong, how the dog behaves, how long it's been there.">
          <textarea name="description" required minLength={10} maxLength={2000} rows={4} className={inputClass} />
        </Field>
      </Step>

      <ErrorNote>{error}</ErrorNote>
      <Button type="submit" disabled={create.isPending} className="w-full">
        {create.isPending ? <Spinner /> : <Send aria-hidden />}
        {create.isPending ? "Posting…" : "Post report"}
      </Button>
    </form>
  );
}

/** A numbered section of the intake form. */
function Step({ n, title, hint, children }: { n: number; title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="rounded-xl bg-card p-4 shadow-card sm:p-5">
      <div className="mb-4 flex gap-3">
        <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-ink text-xs font-semibold text-white tabular-nums">
          {n}
        </span>
        <div>
          <h2 className="text-base leading-7 font-semibold">{title}</h2>
          {hint && <p className="text-sm text-ink-3">{hint}</p>}
        </div>
      </div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

function usePreviews(files: File[]) {
  const [urls, setUrls] = useState<string[]>([]);
  useEffect(() => {
    const next = files.map((f) => URL.createObjectURL(f));
    setUrls(next);
    return () => next.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);
  return urls;
}
