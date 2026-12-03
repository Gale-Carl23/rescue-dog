import { useEffect, useState, type FormEvent } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Navigate, useNavigate } from "react-router";
import { errorMessage } from "../api/client";
import { useCreateReport } from "../api/reports";
import type { Condition, Urgency } from "../api/types";
import { Button, ErrorNote, Field, inputClass, urgencyPin } from "../components/ui";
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
      <div className="mx-auto max-w-lg p-6">
        <h1 className="text-2xl font-bold">Verify your email first</h1>
        <p className="mt-2 text-stone-700">
          We sent a link to <b>{user.email}</b>. Verifying keeps fake reports off the map. Use “Resend link” at the
          top if you can't find it.
        </p>
      </div>
    );

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-2xl space-y-8 px-4 py-6 pb-28">
      <h1 className="text-2xl font-bold">Report a dog that needs help</h1>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">1. Photos</h2>
        <p className="text-sm text-stone-600">Up to {MAX_PHOTOS}. Clear photos help rescuers recognise the dog.</p>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
          {previews.map((src, i) => (
            <div key={src} className="relative">
              <img src={src} alt={`Photo ${i + 1}`} className="aspect-square w-full rounded-lg object-cover" />
              <button
                type="button"
                onClick={() => setPhotos((cur) => cur.filter((_, j) => j !== i))}
                className="absolute top-1 right-1 rounded-full bg-black/60 px-2 text-sm text-white"
                aria-label={`Remove photo ${i + 1}`}
              >
                ×
              </button>
            </div>
          ))}
          {photos.length < MAX_PHOTOS && (
            <label className="flex aspect-square cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-stone-300 text-sm text-stone-600 hover:border-brand-500">
              <span className="text-2xl">📷</span>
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
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">2. Where is the dog?</h2>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="secondary" onClick={useMyLocation} disabled={locating}>
            {locating ? "Getting location…" : "◎ Use my current location"}
          </Button>
          <span className="text-sm text-stone-600">or tap the map. Drag the pin to adjust.</span>
        </div>
        <div className="h-72 overflow-hidden rounded-xl ring-1 ring-stone-300">
          <MapContainer center={DEFAULT_VIEW.center} zoom={DEFAULT_VIEW.zoom} className="h-full w-full">
            <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
            <PinPicker point={point} onPick={setPoint} />
            <FlyTo point={point} />
          </MapContainer>
        </div>
        {point && (
          <p className="text-xs text-stone-500">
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
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold">3. About the dog</h2>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Condition</legend>
          <div className="flex flex-wrap gap-2">
            {CONDITIONS.map((c) => (
              <button
                type="button"
                key={c.value}
                aria-pressed={condition === c.value}
                onClick={() => setCondition(c.value)}
                className={`min-h-10 rounded-full px-3 text-sm ring-1 ring-inset ${
                  condition === c.value ? "bg-stone-900 text-white ring-stone-900" : "bg-white ring-stone-300"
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
                className={`flex cursor-pointer items-start gap-3 rounded-lg p-3 ring-1 ring-inset ${
                  urgency === u.value ? "bg-brand-50 ring-2 ring-brand-600" : "bg-white ring-stone-300"
                }`}
              >
                <input
                  type="radio"
                  name="urgency-choice"
                  className="mt-1"
                  checked={urgency === u.value}
                  onChange={() => setUrgency(u.value)}
                />
                <span>
                  <span className="flex items-center gap-2 font-semibold">
                    <span className={`pin pin-${u.value} !h-3 !w-3 !border-0`} /> {u.label}
                  </span>
                  <span className="text-sm text-stone-600">{u.hint}</span>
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
      </section>

      <ErrorNote>{error}</ErrorNote>
      <Button type="submit" disabled={create.isPending} className="w-full">
        {create.isPending ? "Posting…" : "Post report"}
      </Button>
    </form>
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
