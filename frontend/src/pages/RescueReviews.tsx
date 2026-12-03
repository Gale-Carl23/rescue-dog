import { Link } from "react-router";
import { useRescueReviews } from "../api/reports";
import type { ReportDetail } from "../api/types";
import { UrgencyBadge } from "../components/ui";
import { useAuth } from "../lib/auth";
import { conditionLabel, timeAgo } from "../lib/labels";

/** Admins: rescues reported by rescuers, waiting for someone to check the proof photo. */
export default function RescueReviews() {
  const { user } = useAuth();
  const { data, isLoading, isError } = useRescueReviews(!!user?.is_staff);

  if (!user?.is_staff) return <p className="p-6">Only admins can check rescues.</p>;

  return (
    <div className="mx-auto w-full max-w-4xl space-y-4 px-4 py-6">
      <div>
        <h1 className="text-2xl font-bold">Rescues to check</h1>
        <p className="text-sm text-stone-600">
          Rescuers sent these photos as proof. Open one to confirm it (the dog is marked rescued and leaves the map) or
          send it back with a reason.
        </p>
      </div>
      {isLoading && <p>Loading…</p>}
      {isError && <p className="text-red-700">Couldn't load the list.</p>}
      {data && data.results.length === 0 && (
        <p className="rounded-xl bg-white p-6 text-center text-stone-600 ring-1 ring-stone-200">
          Nothing to check right now. 🐾
        </p>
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
    <li className="overflow-hidden rounded-xl bg-white ring-1 ring-stone-200">
      <Link to={`/reports/${report.id}`} className="block hover:bg-stone-50">
        <div className="grid grid-cols-2 gap-px bg-stone-200">
          <figure className="bg-white">
            {report.photos[0] && <img src={report.photos[0].thumbnail} alt="" className="h-36 w-full object-cover" />}
            <figcaption className="px-2 py-1 text-xs text-stone-500">Reported</figcaption>
          </figure>
          <figure className="bg-white">
            {proof && <img src={proof.photo} alt="" className="h-36 w-full object-cover" />}
            <figcaption className="px-2 py-1 text-xs text-stone-500">Rescue proof</figcaption>
          </figure>
        </div>
        <div className="space-y-1 p-3 text-sm">
          <div className="flex items-center gap-2">
            <UrgencyBadge urgency={report.urgency} />
            <span className="font-semibold">{conditionLabel(report.condition)} dog</span>
          </div>
          <p className="text-stone-600">
            {report.claimed_by?.display_name ?? "Rescuer"}
            {report.rescue_reported_at && ` · sent ${timeAgo(report.rescue_reported_at)}`}
          </p>
          {proof?.note && <p className="line-clamp-2 text-stone-800">“{proof.note}”</p>}
          <p className="font-semibold text-brand-700">Check photo →</p>
        </div>
      </Link>
    </li>
  );
}
