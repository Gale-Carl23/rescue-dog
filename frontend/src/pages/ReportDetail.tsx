import {
  Archive,
  ArrowLeft,
  ArrowUpRight,
  BadgeCheck,
  Camera,
  Car,
  CircleCheck,
  CircleX,
  EyeOff,
  Flag,
  HandHeart,
  ImagePlus,
  Mail,
  MapPinOff,
  Paperclip,
  Phone,
  RotateCcw,
  SearchX,
  Send,
  Undo2,
  UserCheck,
  type LucideIcon,
} from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { MapContainer, Marker, TileLayer } from "react-leaflet";
import { Link, useParams } from "react-router";
import { errorMessage } from "../api/client";
import { useReport, useReportActions } from "../api/reports";
import type { ReportDetail, ReportStatus } from "../api/types";
import {
  Button,
  CaseTag,
  EmptyState,
  ErrorNote,
  STATUS_ICON,
  Spinner,
  StatusBadge,
  UrgencyBadge,
  buttonClass,
  inputClass,
  linkClass,
  pinStateFor,
  urgencyPin,
} from "../components/ui";
import { useAuth } from "../lib/auth";
import { STATUS_LABEL, TILE_ATTRIBUTION, TILE_URL, conditionLabel, timeAgo } from "../lib/labels";

type Move = { to: ReportStatus; label: string; icon: LucideIcon; variant?: "secondary" | "danger" };

/** Next steps the rescuer handling the report can take from each status.
 * "Dog rescued" isn't here: the rescuer sends a photo (RescueReportForm) and an admin confirms it. */
const HANDLER_MOVES: Partial<Record<ReportStatus, Move[]>> = {
  claimed: [
    { to: "en_route", label: "I'm on my way", icon: Car },
    { to: "not_found", label: "Couldn't find the dog", icon: SearchX, variant: "secondary" },
  ],
  en_route: [{ to: "not_found", label: "Couldn't find the dog", icon: SearchX, variant: "secondary" }],
  rescued: [{ to: "closed", label: "Close report", icon: Archive, variant: "secondary" }],
  not_found: [
    { to: "open", label: "Reopen for other rescuers", icon: RotateCcw },
    { to: "closed", label: "Close report", icon: Archive, variant: "secondary" },
  ],
};

const cardClass = "rounded-xl bg-card p-4 shadow-card";

export default function ReportDetailPage() {
  const { id } = useParams();
  const { data: report, isLoading, isError } = useReport(id);

  if (isLoading)
    return (
      <p className="flex items-center gap-2 p-6 text-sm text-ink-3">
        <Spinner /> Loading report…
      </p>
    );
  if (isError || !report)
    return (
      <div className="mx-auto w-full max-w-md p-6">
        <EmptyState icon={MapPinOff} title="Report not found">
          It may have been removed.{" "}
          <Link to="/" className={linkClass}>
            Back to the map
          </Link>
        </EmptyState>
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
  const hasActions =
    p.can_report_rescue || p.can_claim || moves.length > 0 || p.can_unclaim || (p.is_owner && report.status === "open");

  return (
    <div className="mx-auto grid w-full max-w-6xl grid-cols-1 gap-x-8 gap-y-6 px-4 py-5 pb-28 lg:grid-cols-[minmax(0,1fr)_23rem] lg:grid-rows-[auto_1fr]">
      {/* ---- case header: photos + what's wrong */}
      <div className="space-y-5 lg:col-start-1">
        <Link to="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-ink-3 hover:text-ink">
          <ArrowLeft className="h-4 w-4" aria-hidden /> Map
        </Link>

        {report.photos.length > 0 && (
          <div className="space-y-2">
            <img
              src={report.photos[activePhoto]?.image}
              alt={`Photo of the reported dog: ${report.description.slice(0, 80)}`}
              className="photo max-h-[30rem] w-full rounded-xl bg-ink object-contain"
            />
            {report.photos.length > 1 && (
              <div className="flex gap-2 overflow-x-auto">
                {report.photos.map((ph, i) => (
                  <button
                    key={ph.id}
                    onClick={() => setActivePhoto(i)}
                    aria-label={`Show photo ${i + 1}`}
                    aria-pressed={i === activePhoto}
                    className="flex-none rounded-lg"
                  >
                    <img
                      src={ph.thumbnail}
                      alt=""
                      className={`photo h-16 w-16 rounded-lg object-cover transition-opacity ${
                        i === activePhoto ? "ring-2 ring-brand-600 ring-offset-2 ring-offset-paper" : "opacity-70 hover:opacity-100"
                      }`}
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
            {report.is_hidden && (
              <span className="inline-flex h-6 items-center gap-1 rounded-md bg-critical/8 px-2 text-xs font-medium text-critical">
                <EyeOff className="h-3.5 w-3.5" aria-hidden /> Hidden from the public
              </span>
            )}
          </div>
          <h1 className="mt-3 text-[1.75rem] leading-tight font-semibold">{conditionLabel(report.condition)} dog</h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-ink-3">
            <span>
              Reported {timeAgo(report.created_at)} by <span className="font-medium text-ink-2">{report.reporter.display_name}</span>
            </span>
            <span aria-hidden>·</span>
            <CaseTag id={report.id} />
          </p>
          <p className="mt-4 text-[0.9375rem] leading-relaxed whitespace-pre-line text-ink">{report.description}</p>
          {(report.dog_size || report.color_markings) && (
            <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg bg-line text-sm ring-1 ring-line">
              {report.dog_size && <Fact label="Size" value={<span className="capitalize">{report.dog_size}</span>} />}
              {report.color_markings && <Fact label="Colour / markings" value={report.color_markings} />}
            </dl>
          )}
        </div>
      </div>

      {/* ---- what to do now (comes right after the header on phones) */}
      <aside className="space-y-4 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start lg:pt-9">
        <RescueStatusPanel report={report} />

        {(hasActions || error) && (
          <div className={`${cardClass} space-y-2`}>
            {p.can_report_rescue && <RescueReportForm reportId={report.id} />}
            {p.can_claim && (
              <Button className="w-full" disabled={busy} onClick={() => run(() => actions.claim.mutateAsync())}>
                <HandHeart aria-hidden /> I'll rescue this dog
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
                <m.icon aria-hidden /> {m.label}
              </Button>
            ))}
            {p.can_unclaim && (
              <Button variant="ghost" className="w-full" disabled={busy} onClick={() => run(() => actions.unclaim.mutateAsync())}>
                <Undo2 aria-hidden /> Release this report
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
                <Archive aria-hidden /> Close (dog no longer needs help)
              </Button>
            )}
            <ErrorNote>{error}</ErrorNote>
          </div>
        )}
        {!user && (
          <p className="text-sm text-ink-3">
            <Link to={`/login?next=/reports/${report.id}`} className={linkClass}>
              Log in
            </Link>{" "}
            to help with this report.
          </p>
        )}
        {user && !user.is_verified_rescuer && report.status === "open" && !p.is_owner && (
          <p className="text-sm text-ink-3">Only verified rescuers can claim reports.</p>
        )}

        <div className="overflow-hidden rounded-xl bg-card shadow-card">
          <div className="h-52">
            <MapContainer center={[lat, lng]} zoom={report.location_is_approximate ? 15 : 17} className="h-full w-full">
              <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} />
              <Marker position={[lat, lng]} icon={urgencyPin(report.urgency, pinStateFor(report.status))} />
            </MapContainer>
          </div>
          <div className="space-y-3 p-4 text-sm">
            {report.location_is_approximate ? (
              <p className="flex gap-2 text-ink-2">
                <EyeOff className="mt-0.5 h-4 w-4 flex-none text-ink-3" aria-hidden />
                Approximate location (within about 500 m). Verified rescuers see the exact spot.
              </p>
            ) : (
              <>
                {(report.landmark || report.address_text) && (
                  <dl className="space-y-2">
                    {report.landmark && <LocationLine label="Landmark" value={report.landmark} />}
                    {report.address_text && <LocationLine label="Address" value={report.address_text} />}
                  </dl>
                )}
                {report.location_accuracy_m != null && (
                  <p className="text-xs text-ink-3 tabular-nums">GPS accuracy about {report.location_accuracy_m} m</p>
                )}
                <a
                  href={`https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={`${buttonClass("secondary")} w-full`}
                >
                  Get directions <ArrowUpRight aria-hidden />
                </a>
              </>
            )}
          </div>
        </div>

        {report.reporter_contact && (
          <div className={cardClass}>
            <p className="text-xs font-medium tracking-wide text-ink-3 uppercase">Reporter</p>
            <p className="mt-1 font-semibold">
              {report.reporter_contact.first_name} {report.reporter_contact.last_name}
            </p>
            <div className="mt-3 grid gap-2">
              {report.reporter_contact.phone && (
                <a href={`tel:${report.reporter_contact.phone}`} className={`${buttonClass("secondary", "sm")} justify-start`}>
                  <Phone aria-hidden className="text-brand-600" />
                  <span className="tabular-nums">{report.reporter_contact.phone}</span>
                </a>
              )}
              <a href={`mailto:${report.reporter_contact.email}`} className={`${buttonClass("secondary", "sm")} justify-start`}>
                <Mail aria-hidden className="text-brand-600" />
                <span className="truncate">{report.reporter_contact.email}</span>
              </a>
            </div>
          </div>
        )}

        {report.claimed_by && (
          <p className="flex items-center gap-2 px-1 text-sm text-ink-2">
            <UserCheck className="h-4 w-4 text-brand-600" aria-hidden />
            <span>
              Handled by <b className="font-semibold text-ink">{report.claimed_by.display_name}</b>
              {report.claimed_by.organization && <span className="text-ink-3"> · {report.claimed_by.organization}</span>}
            </span>
          </p>
        )}

        {p.can_flag && <FlagForm reportId={report.id} />}
      </aside>

      {/* ---- timeline */}
      <section className="lg:col-start-1">
        <h2 className="mb-4 text-lg font-semibold">Timeline</h2>
        <ol className="relative space-y-5 before:absolute before:top-2 before:bottom-2 before:left-[0.9375rem] before:w-px before:bg-line-strong">
          {report.updates.map((u) => {
            const changed = u.status_to && u.status_to !== u.status_from ? u.status_to : null;
            const Icon = changed ? STATUS_ICON[changed] : Send;
            return (
              <li key={u.id} className="relative flex gap-3">
                <span
                  className={`relative z-10 grid h-8 w-8 flex-none place-items-center rounded-full ring-4 ring-paper ${
                    changed ? "bg-card text-ink-2 shadow-card" : "bg-paper text-ink-4"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden />
                </span>
                <div className="min-w-0 flex-1 pt-1 text-sm">
                  <p className="text-ink-3">
                    {changed && <b className="font-semibold text-ink">{STATUS_LABEL[changed]}</b>}
                    {changed && " · "}
                    <span className="text-ink-2">{u.author?.display_name ?? "Someone"}</span> · {timeAgo(u.created_at)}
                  </p>
                  {u.note && <p className="mt-0.5 whitespace-pre-line text-ink">{u.note}</p>}
                  {u.photo && <img src={u.photo} alt="" className="photo mt-2 max-h-56 rounded-lg" />}
                </div>
              </li>
            );
          })}
        </ol>
        {p.can_post_update && <UpdateForm reportId={report.id} />}
      </section>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="bg-card px-3 py-2.5">
      <dt className="text-xs text-ink-3">{label}</dt>
      <dd className="font-medium text-ink">{value}</dd>
    </div>
  );
}

function LocationLine({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-ink-3">{label}</dt>
      <dd className="text-ink">{value}</dd>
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
        <Camera aria-hidden /> Dog rescued: send proof photo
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
    <form onSubmit={submit} className="space-y-3">
      <div>
        <p className="font-semibold">Report the rescue</p>
        <p className="mt-0.5 text-sm text-ink-3">
          Add a photo of the dog safe with you (in your car, at the shelter or the vet). An admin checks it, then the dog
          is marked rescued and taken off the map.
        </p>
      </div>
      <label className="relative block cursor-pointer overflow-hidden rounded-lg border border-dashed border-line-strong bg-inset text-sm text-ink-3 transition-colors hover:border-brand-500 hover:text-brand-700">
        {preview ? (
          <img src={preview} alt="Selected proof photo" className="max-h-56 w-full object-cover" />
        ) : (
          <span className="flex flex-col items-center gap-1.5 px-4 py-6">
            <ImagePlus className="h-6 w-6" aria-hidden />
            <span className="font-medium">Add proof photo</span>
          </span>
        )}
        <input
          name="photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          required
          className="sr-only"
          onChange={(e) => {
            const file = e.currentTarget.files?.[0];
            setPreview(file ? URL.createObjectURL(file) : undefined);
          }}
        />
      </label>
      <textarea name="note" rows={2} maxLength={2000} placeholder="Where is the dog now? (optional)" className={inputClass} />
      <div className="flex gap-2">
        <Button type="submit" className="flex-1" disabled={reportRescue.isPending}>
          {reportRescue.isPending ? <Spinner /> : <Send aria-hidden />}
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
      <div className="overflow-hidden rounded-xl bg-card shadow-card">
        <div className="flex gap-3 bg-safe-50 p-4">
          <BadgeCheck className="h-6 w-6 flex-none text-safe" aria-hidden />
          <div className="text-sm">
            <p className="font-semibold text-safe">Rescued</p>
            <p className="text-ink-2">
              An admin checked the rescuer's photo{report.rescued_at && ` ${timeAgo(report.rescued_at)}`}. This report is
              no longer on the map.
            </p>
          </div>
        </div>
        {proof && <img src={proof.photo} alt="Rescue proof photo" className="max-h-56 w-full object-cover" />}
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
    <div className="overflow-hidden rounded-xl bg-card shadow-card">
      <div className="border-b border-line bg-pending-50 px-4 py-3 text-sm">
        <p className="font-semibold text-pending">Rescue reported, waiting for an admin to check</p>
        {proof && (
          <p className="text-ink-2">
            {proof.author?.display_name ?? "The rescuer"} sent this photo {timeAgo(proof.created_at)}.
          </p>
        )}
      </div>
      {proof && (
        <a href={proof.photo} target="_blank" rel="noopener noreferrer" className="block bg-ink">
          <img src={proof.photo} alt="Rescue proof photo" className="max-h-64 w-full object-contain" />
        </a>
      )}
      <div className="space-y-3 p-4 text-sm">
        {proof?.note && <p className="whitespace-pre-line text-ink">“{proof.note}”</p>}

        {report.permissions.can_review_rescue &&
          (!rejecting ? (
            <div className="grid gap-2">
              <Button className="w-full" disabled={busy} onClick={() => run(() => confirmRescue.mutateAsync({}))}>
                {confirmRescue.isPending ? <Spinner /> : <CircleCheck aria-hidden />}
                Photo checks out: mark rescued
              </Button>
              <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setRejecting(true)}>
                <CircleX aria-hidden /> Not enough proof
              </Button>
            </div>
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
                  className={`mt-1.5 ${inputClass}`}
                />
              </label>
              <div className="flex gap-2">
                <Button type="submit" variant="danger" className="flex-1" disabled={busy || !reason.trim()}>
                  <Undo2 aria-hidden /> Send back to rescuer
                </Button>
                <Button type="button" variant="secondary" onClick={() => setRejecting(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          ))}
        <ErrorNote>{error}</ErrorNote>
      </div>
    </div>
  );
}

function UpdateForm({ reportId }: { reportId: string }) {
  const { postUpdate } = useReportActions(reportId);
  const [error, setError] = useState("");
  const [fileName, setFileName] = useState("");

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formEl = e.currentTarget;
    const form = new FormData(formEl);
    if (!(form.get("photo") as File | null)?.size) form.delete("photo");
    setError("");
    try {
      await postUpdate.mutateAsync(form);
      formEl.reset();
      setFileName("");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <form onSubmit={submit} className="mt-5 ml-11 space-y-2 rounded-xl bg-card p-3 shadow-card">
      <textarea
        name="note"
        rows={2}
        maxLength={2000}
        placeholder="Add an update…"
        className={`${inputClass} !bg-transparent !ring-0 focus:!ring-0`}
      />
      <div className="flex items-center justify-between gap-2 border-t border-line pt-2">
        <label className={`${buttonClass("ghost", "sm")} min-w-0 cursor-pointer`}>
          <Paperclip aria-hidden />
          <span className="truncate">{fileName || "Attach photo"}</span>
          <input
            name="photo"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="sr-only"
            onChange={(e) => setFileName(e.currentTarget.files?.[0]?.name ?? "")}
          />
        </label>
        <Button type="submit" size="sm" disabled={postUpdate.isPending}>
          {postUpdate.isPending ? <Spinner /> : <Send aria-hidden />} Post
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

  if (message) return <p className="px-1 text-sm text-ink-3">{message}</p>;
  if (!open)
    return (
      <button
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1.5 px-1 text-sm text-ink-3 hover:text-critical"
      >
        <Flag className="h-3.5 w-3.5" aria-hidden /> Report a problem with this post
      </button>
    );

  return (
    <form
      className={`${cardClass} space-y-2`}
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
      <p className="flex items-center gap-1.5 text-sm font-semibold">
        <Flag className="h-4 w-4 text-critical" aria-hidden /> Report a problem
      </p>
      <select name="reason" className={inputClass} defaultValue="spam">
        <option value="spam">Spam</option>
        <option value="fake">Fake / not a real dog in need</option>
        <option value="duplicate">Duplicate</option>
        <option value="inappropriate">Inappropriate content</option>
        <option value="other">Other</option>
      </select>
      <input name="details" maxLength={500} placeholder="Details (optional)" className={inputClass} />
      <div className="flex gap-2">
        <Button type="submit" variant="danger" size="sm" disabled={flag.isPending}>
          Send to moderators
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
