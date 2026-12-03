import { ClipboardList, HandHeart, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link, Navigate } from "react-router";
import { useAssignedReports, useMyReports } from "../api/reports";
import type { Paginated, ReportListItem } from "../api/types";
import { EmptyState, ReportCard, Spinner, linkClass } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function MyReports() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login?next=/my-reports" replace />;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-10 px-4 py-6 pb-28">
      {user.is_verified_rescuer && <Assigned />}
      <Mine />
    </div>
  );
}

function ReportList({
  title,
  query,
  emptyIcon,
  emptyTitle,
  empty,
}: {
  title: string;
  query: { data?: Paginated<ReportListItem>; isLoading: boolean };
  emptyIcon: LucideIcon;
  emptyTitle: string;
  empty: ReactNode;
}) {
  const { data, isLoading } = query;
  return (
    <section>
      <div className="mb-3 flex items-baseline gap-2">
        <h1 className="text-[1.375rem] font-semibold">{title}</h1>
        {data && data.count > 0 && <span className="text-sm text-ink-3 tabular-nums">{data.count}</span>}
      </div>
      {isLoading && (
        <p className="flex items-center gap-2 text-sm text-ink-3">
          <Spinner /> Loading…
        </p>
      )}
      {data?.results.length === 0 && (
        <EmptyState icon={emptyIcon} title={emptyTitle}>
          {empty}
        </EmptyState>
      )}
      <div className="space-y-2">
        {data?.results.map((r) => (
          <ReportCard key={r.id} report={r} />
        ))}
      </div>
    </section>
  );
}

function Mine() {
  return (
    <ReportList
      title="Dogs I reported"
      query={useMyReports()}
      emptyIcon={ClipboardList}
      emptyTitle="No reports yet"
      empty={
        <>
          Seen a dog that needs help?{" "}
          <Link to="/report/new" className={linkClass}>
            Report one
          </Link>
          .
        </>
      }
    />
  );
}

function Assigned() {
  return (
    <ReportList
      title="My rescues"
      query={useAssignedReports()}
      emptyIcon={HandHeart}
      emptyTitle="You haven't claimed any reports"
      empty={
        <Link to="/" className={linkClass}>
          Find dogs near you
        </Link>
      }
    />
  );
}
