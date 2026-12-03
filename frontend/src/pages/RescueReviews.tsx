import { ArrowRight, Inbox, ShieldAlert } from "lucide-react";
import { Link } from "react-router";
import { useRescueReviews } from "../api/reports";
import type { ReportDetail } from "../api/types";
import { CaseTag, EmptyState, PageHeader, Spinner, UrgencyBadge, linkClass } from "../components/ui";
import { useAuth } from "../lib/auth";
import { conditionLabel, timeAgo } from "../lib/labels";

/** Admins: rescues reported by rescuers, waiting for someone to check the proof photo. */
export default function RescueReviews() {
  const { user } = useAuth();
  const { data, isLoading, isError } = useRescueReviews(!!user?.is_staff);

  if (!user?.is_staff)
    return (
      <div className="mx-auto w-full max-w-md p-6">
        <EmptyState icon={ShieldAlert} title="Admins only">
          Only admins can check rescues.
        </EmptyState>
      </div>
    );

  return (
    <div className="mx-auto w-full max-w-4xl space-y-5 px-4 py-6 pb-28">
      <PageHeader
        title="Rescues to check"
        description="Rescuers sent these photos as proof. Open one to confirm it (the dog is marked rescued and leaves the map) or send it back with a reason."
      />
      {isLoading && (
        <p className="flex items-center gap-2 text-sm text-ink-3">
          <Spinner /> Loading…
        </p>
      )}
      {isError && <p className="text-sm text-critical">Couldn't load the list.</p>}
      {data && data.results.length === 0 && (
        <EmptyState icon={Inbox} title="All caught up">
          No rescues are waiting to be checked.
        </EmptyState>
      )}
      <ul className="grid gap-4 sm:grid-cols-2">
        {data?.results.map((r) => (
          <ReviewCard key={r.id} report={r} />
        ))}
      </ul>
    </div>
  );
}

function ReviewCard({ report }: { report: ReportDetail }) {
  const proof = report.rescue_proof;
  return (
    <li className="overflow-hidden rounded-xl bg-card shadow-card transition-shadow hover:shadow-float">
      <Link to={`/reports/${report.id}`} className="group block">
        <div className="grid grid-cols-2 gap-px bg-line">
          <Photo src={report.photos[0]?.thumbnail} caption="Reported" />
          <Photo src={proof?.photo} caption="Rescue proof" highlight />
        </div>
        <div className="space-y-1.5 p-4 text-sm">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold">{conditionLabel(report.condition)} dog</span>
            <CaseTag id={report.id} />
          </div>
          <div className="flex flex-wrap items-center gap-2 text-ink-3">
            <UrgencyBadge urgency={report.urgency} />
            <span>
              {report.claimed_by?.display_name ?? "Rescuer"}
              {report.rescue_reported_at && ` · sent ${timeAgo(report.rescue_reported_at)}`}
            </span>
          </div>
          {proof?.note && <p className="line-clamp-2 text-ink-2">“{proof.note}”</p>}
          <p className={`${linkClass} inline-flex items-center gap-1 pt-1`}>
            Check photo <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
          </p>
        </div>
      </Link>
    </li>
  );
}

function Photo({ src, caption, highlight = false }: { src?: string; caption: string; highlight?: boolean }) {
  return (
    <figure className="relative bg-inset">
      {src ? <img src={src} alt="" className="h-40 w-full object-cover" /> : <div className="h-40" />}
      <figcaption
        className={`absolute bottom-2 left-2 rounded-md px-1.5 py-0.5 text-[0.6875rem] font-semibold ${
          highlight ? "bg-pending text-white" : "bg-card/90 text-ink-2"
        }`}
      >
        {caption}
      </figcaption>
    </figure>
  );
}
