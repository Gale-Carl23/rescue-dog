import { useState, type FormEvent } from "react";
import { MapContainer, Marker, TileLayer } from "react-leaflet";
import { Link, useParams } from "react-router";
import { errorMessage } from "../api/client";
import { useReport, useReportActions } from "../api/reports";
import type { ReportDetail, ReportStatus } from "../api/types";
import { Button, ErrorNote, StatusBadge, UrgencyBadge, inputClass, urgencyPin } from "../components/ui";
import { useAuth } from "../lib/auth";
import { STATUS_LABEL, TILE_ATTRIBUTION, TILE_URL, conditionLabel, timeAgo } from "../lib/labels";

/** Next steps the rescuer handling the report can take from each status.
 * "Dog rescued" isn't here: the rescuer sends a photo (RescueReportForm) and an admin confirms it. */
const HANDLER_MOVES: Partial<Record<ReportStatus, { to: ReportStatus; label: string; variant?: "secondary" | "danger" }[]>> = {
  claimed: [
    { to: "en_route", label: "I'm on my way" },
    { to: "not_found", label: "Couldn't find the dog", variant: "secondary" },
  ],
  en_route: [{ to: "not_found", label: "Couldn't find the dog", variant: "secondary" }],
  rescued: [{ to: "closed", label: "Close report", variant: "secondary" }],
  not_found: [
    { to: "open", label: "Reopen for other rescuers" },
    { to: "closed", label: "Close report", variant: "secondary" },
  ],
};

export default function ReportDetailPage() {
  const { id } = useParams();
  const { data: report, isLoading, isError } = useReport(id);

  if (isLoading) return <p className="p-6">Loading…</p>;
  if (isError || !report)
    return (
      <div className="p-6">
        <p>This report doesn't exist or was removed.</p>
        <Link to="/" className="font-semibold text-brand-700">
          Back to the map
        </Link>
      </div>
    );

  return <ReportView report={report} />;
}

function ReportView({ report }: { report: ReportDetail }) {
  const { user } = useAuth();
  const actions = useReportActions(report.id);
  const [error, setError] = useState("");
  const [activePhoto, setActivePhoto] = useState(0);
  const lat = Number(report.latitude);
  const lng = Number(report.longitude);
  const p = report.permissions;

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const moves = p.is_handler ? (HANDLER_MOVES[report.status] ?? []) : [];
  const busy = actions.claim.isPending || actions.unclaim.isPending || actions.setStatus.isPending;

  return (
    <div className="mx-auto grid w-full max-w-5xl grid-cols-1 gap-6 px-4 py-6 pb-28 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="space-y-5">
        {report.photos.length > 0 && (
          <div className="space-y-2">
            <img
              src={report.photos[activePhoto]?.image}
              alt={`Photo of the reported dog: ${report.description.slice(0, 80)}`}
              className="max-h-[28rem] w-full rounded-xl bg-stone-200 object-contain"
            />
            {report.photos.length > 1 && (
              <div className="flex gap-2 overflow-x-auto">
                {report.photos.map((ph, i) => (
                  <button key={ph.id} onClick={() => setActivePhoto(i)} aria-label={`Show photo ${i + 1}`}>
                    <img
                      src={ph.thumbnail}
                      alt=""
                      className={`h-16 w-16 rounded-lg object-cover ${i === activePhoto ? "ring-2 ring-brand-600" : ""}`}
                    />
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <div>
          <div className="flex flex-wrap items-center gap-2">
            <UrgencyBadge urgency={report.urgency} />
            <StatusBadge status={report.status} />
            {report.is_hidden && <span className="text-xs font-semibold text-red-700">Hidden from the public</span>}
          </div>
          <h1 className="mt-2 text-2xl font-bold">{conditionLabel(report.condition)} dog</h1>
          <p className="text-sm text-stone-500">
            Reported {timeAgo(report.created_at)} by {report.reporter.display_name}
          </p>
          <p className="mt-3 whitespace-pre-line text-stone-800">{report.description}</p>
          <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
            {report.dog_size && (
              <>
                <dt className="text-stone-500">Size</dt>
                <dd className="capitalize">{report.dog_size}</dd>
              </>
            )}
            {report.color_markings && (
              <>
                <dt className="text-stone-500">Colour / markings</dt>
                <dd>{report.color_markings}</dd>
              </>
            )}
          </dl>
        </div>

        <section>
          <h2 className="mb-3 text-lg font-semibold">Timeline</h2>
          <ol className="space-y-3 border-l-2 border-stone-200 pl-4">
            {report.updates.map((u) => (
              <li key={u.id} className="text-sm">
                <p className="text-stone-500">
                  {timeAgo(u.created_at)} · {u.author?.display_name ?? "Someone"}
                  {u.status_to && u.status_to !== u.status_from && (
                    <>
                      {" · "}
                      <b className="text-stone-800">{STATUS_LABEL[u.status_to]}</b>
                    </>
                  )}
                </p>
                {u.note && <p className="whitespace-pre-line text-stone-800">{u.note}</p>}
                {u.photo && <img src={u.photo} alt="" className="mt-2 max-h-48 rounded-lg" />}
              </li>
            ))}
          </ol>
          {p.can_post_update && <UpdateForm reportId={report.id} />}
        </section>
      </div>

      <aside className="space-y-4">
        <div className="h-56 overflow-hidden rounded-xl ring-1 ring-stone-300">
          <MapContainer center={[lat, lng]} zoom={report.location_is_approximate ? 15 : 17} className="h-full w-full">
            <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
            <Marker position={[lat, lng]} icon={urgencyPin(report.urgency)} />
          </MapContainer>
        </div>

        {report.location_is_approximate ? (
          <p className="rounded-lg bg-stone-100 p-3 text-sm text-stone-700">
            Location is approximate (within about 500 m). Verified rescuers see the exact spot.
          </p>
        ) : (
          <div className="space-y-1 text-sm">
            {report.landmark && (
              <p>
                <span className="text-stone-500">Landmark:</span> {report.landmark}
              </p>
            )}
            {report.address_text && (
              <p>
                <span className="text-stone-500">Address:</span> {report.address_text}
              </p>
            )}
            {report.location_accuracy_m != null && (
              <p className="text-stone-500">GPS accuracy about {report.location_accuracy_m} m</p>
            )}
            <a
              href={`https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-stone-900 px-4 font-semibold text-white"
            >
              Get directions ↗
            </a>
          </div>
        )}

        {report.reporter_contact && (
          <div className="rounded-xl bg-blue-50 p-4 text-sm ring-1 ring-blue-200">
            <p className="font-semibold text-blue-900">Reporter contact</p>
            <p>
              {report.reporter_contact.first_name} {report.reporter_contact.last_name}
            </p>
            {report.reporter_contact.phone && (
              <a href={`tel:${report.reporter_contact.phone}`} className="block font-semibold text-blue-800">
                {report.reporter_contact.phone}
              </a>
            )}
            <a href={`mailto:${report.reporter_contact.email}`} className="block text-blue-800">
              {report.reporter_contact.email}
            </a>
          </div>
        )}

        {report.claimed_by && (
          <p className="text-sm text-stone-700">
            Handled by <b>{report.claimed_by.display_name}</b>
            {report.claimed_by.organization && ` (${report.claimed_by.organization})`}
          </p>
        )}

        <RescueStatusPanel report={report} />

        <div className="space-y-2">
          {p.can_report_rescue && <RescueReportForm reportId={report.id} />}
          {p.can_claim && (
            <Button className="w-full" disabled={busy} onClick={() => run(() => actions.claim.mutateAsync())}>
              I'll rescue this dog
            </Button>
          )}
          {moves.map((m) => (
            <Button
              key={m.to}
              variant={m.variant ?? "primary"}
              className="w-full"
              disabled={busy}
              onClick={() => run(() => actions.setStatus.mutateAsync({ status: m.to }))}
            >
              {m.label}
            </Button>
          ))}
          {p.can_unclaim && (
            <Button variant="danger" className="w-full" disabled={busy} onClick={() => run(() => actions.unclaim.mutateAsync())}>
              Release this report
            </Button>
          )}
          {p.is_owner && report.status === "open" && (
            <Button
              variant="secondary"
              className="w-full"
              disabled={busy}
              onClick={() =>
                run(() => actions.setStatus.mutateAsync({ status: "closed", note: "Closed by the reporter." }))
              }
            >
              Close (dog no longer needs help)
            </Button>
          )}
          {!user && (
            <p className="text-sm text-stone-600">
              <Link to={`/login?next=/reports/${report.id}`} className="font-semibold text-brand-700">
                Log in
              </Link>{" "}
              to help with this report.
            </p>
          )}
          {user && !user.is_verified_rescuer && report.status === "open" && !p.is_owner && (
            <p className="text-sm text-stone-600">Only verified rescuers can claim reports.</p>
          )}
          <ErrorNote>{error}</ErrorNote>
        </div>

        {p.can_flag && <FlagForm reportId={report.id} />}
      </aside>
    </div>
  );
}

/** Rescuer: "the dog is safe", with a photo. The report waits for an admin to check it. */
function RescueReportForm({ reportId }: { reportId: string }) {
  const { reportRescue } = useReportActions(reportId);
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState<string>();
  const [error, setError] = useState("");

  if (!open)
    return (
      <Button className="w-full" onClick={() => setOpen(true)}>
        Dog rescued: send proof photo
      </Button>
    );

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (!(form.get("photo") as File | null)?.size) {
      setError("Add a photo of the dog, safe with you. An admin checks it before the report leaves the map.");
      return;
    }
    setError("");
    try {
      await reportRescue.mutateAsync(form);
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl bg-green-50 p-4 ring-1 ring-green-200">
      <p className="font-semibold text-green-900">Report the rescue</p>
      <p className="text-sm text-green-900">
        Add a photo of the dog safe with you (in your car, at the shelter or the vet). An admin checks it, then the dog is
        marked rescued and taken off the map.
      </p>
      <label className="block text-sm font-medium">
        Proof photo
        <input
          name="photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          required
          className="mt-1 block w-full text-sm"
          onChange={(e) => {
            const file = e.currentTarget.files?.[0];
            setPreview(file ? URL.createObjectURL(file) : undefined);
          }}
        />
      </label>
      {preview && <img src={preview} alt="Selected proof photo" className="max-h-48 rounded-lg" />}
      <textarea
        name="note"
        rows={2}
        maxLength={2000}
        placeholder="Where is the dog now? (optional)"
        className={inputClass}
      />
      <div className="flex gap-2">
        <Button type="submit" disabled={reportRescue.isPending}>
          {reportRescue.isPending ? "Sending…" : "Send for checking"}
        </Button>
        <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </form>
  );
}

/** Shows the rescue proof while it waits for an admin (with Confirm/Reject for admins), and after it's confirmed. */
function RescueStatusPanel({ report }: { report: ReportDetail }) {
  const { confirmRescue, rejectRescue } = useReportActions(report.id);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const proof = report.rescue_proof;

  if (report.status === "rescued" || (report.status === "closed" && report.rescued_at)) {
    return (
      <div className="rounded-xl bg-green-50 p-4 text-sm ring-1 ring-green-200">
        <p className="font-semibold text-green-900">🎉 Rescued</p>
        <p className="text-green-900">
          An admin checked the rescuer's photo{report.rescued_at && ` ${timeAgo(report.rescued_at)}`}. This report is
          no longer shown on the map.
        </p>
        {proof && <img src={proof.photo} alt="Rescue proof photo" className="mt-2 max-h-56 w-full rounded-lg object-cover" />}
      </div>
    );
  }
  if (report.status !== "rescue_pending") return null;

  const busy = confirmRescue.isPending || rejectRescue.isPending;
  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div className="space-y-3 rounded-xl bg-amber-50 p-4 text-sm ring-1 ring-amber-300">
      <div>
        <p className="font-semibold text-amber-950">Rescue reported, waiting for an admin to check</p>
        {proof && (
          <p className="text-amber-900">
            {proof.author?.display_name ?? "The rescuer"} sent this photo {timeAgo(proof.created_at)}.
          </p>
        )}
      </div>
      {proof && (
        <a href={proof.photo} target="_blank" rel="noopener noreferrer">
          <img src={proof.photo} alt="Rescue proof photo" className="max-h-64 w-full rounded-lg bg-white object-contain" />
        </a>
      )}
      {proof?.note && <p className="whitespace-pre-line text-stone-800">“{proof.note}”</p>}

      {report.permissions.can_review_rescue && (
        <div className="space-y-2 border-t border-amber-200 pt-3">
          {!rejecting ? (
            <>
              <Button className="w-full" disabled={busy} onClick={() => run(() => confirmRescue.mutateAsync({}))}>
                ✓ Photo checks out: mark rescued
              </Button>
              <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setRejecting(true)}>
                Not enough proof…
              </Button>
            </>
          ) : (
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                run(async () => {
                  await rejectRescue.mutateAsync({ reason });
                  setRejecting(false);
                  setReason("");
                });
              }}
            >
              <label className="block font-medium">
                Tell the rescuer what's wrong
                <textarea
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  rows={2}
                  maxLength={2000}
                  required
                  placeholder="e.g. The photo is too dark, please send a clearer one."
                  className={`mt-1 ${inputClass}`}
                />
              </label>
              <div className="flex gap-2">
                <Button type="submit" variant="danger" disabled={busy || !reason.trim()}>
                  Send back to rescuer
                </Button>
                <Button type="button" variant="secondary" onClick={() => setRejecting(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}

function UpdateForm({ reportId }: { reportId: string }) {
  const { postUpdate } = useReportActions(reportId);
  const [error, setError] = useState("");

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formEl = e.currentTarget;
    const form = new FormData(formEl);
    if (!(form.get("photo") as File | null)?.size) form.delete("photo");
    setError("");
    try {
      await postUpdate.mutateAsync(form);
      formEl.reset();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <form onSubmit={submit} className="mt-4 space-y-2 rounded-xl bg-white p-3 ring-1 ring-stone-200">
      <textarea name="note" rows={2} maxLength={2000} placeholder="Add an update…" className={inputClass} />
      <div className="flex items-center justify-between gap-2">
        <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" className="min-w-0 flex-1 text-sm" />
        <Button type="submit" disabled={postUpdate.isPending}>
          Post
        </Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </form>
  );
}

function FlagForm({ reportId }: { reportId: string }) {
  const { flag } = useReportActions(reportId);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");

  if (message) return <p className="text-sm text-stone-600">{message}</p>;
  if (!open)
    return (
      <button onClick={() => setOpen(true)} className="text-sm text-stone-500 underline">
        Report a problem with this post
      </button>
    );

  return (
    <form
      className="space-y-2"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        try {
          await flag.mutateAsync({ reason: String(form.get("reason")), details: String(form.get("details") ?? "") });
          setMessage("Thanks. A moderator will review this report.");
        } catch (err) {
          setMessage(errorMessage(err));
        }
      }}
    >
      <select name="reason" className={inputClass} defaultValue="spam">
        <option value="spam">Spam</option>
        <option value="fake">Fake / not a real dog in need</option>
        <option value="duplicate">Duplicate</option>
        <option value="inappropriate">Inappropriate content</option>
        <option value="other">Other</option>
      </select>
      <input name="details" maxLength={500} placeholder="Details (optional)" className={inputClass} />
      <Button type="submit" variant="danger" disabled={flag.isPending}>
        Send to moderators
      </Button>
    </form>
  );
}
