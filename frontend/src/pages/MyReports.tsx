import { Link, Navigate } from "react-router";
import { useAssignedReports, useMyReports } from "../api/reports";
import { ReportCard } from "../components/ui";
import { useAuth } from "../lib/auth";

export default function MyReports() {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login?next=/my-reports" replace />;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-8 px-4 py-6 pb-28">
      {user.is_verified_rescuer && <Assigned />}
      <Mine />
    </div>
  );
}

function Mine() {
  const { data, isLoading } = useMyReports();
  return (
    <section>
      <h1 className="mb-3 text-2xl font-bold">Dogs I reported</h1>
      {isLoading && <p>Loading…</p>}
      {data?.results.length === 0 && (
        <p className="text-stone-600">
          You haven't reported any dogs yet.{" "}
          <Link to="/report/new" className="font-semibold text-brand-700">
            Report one
          </Link>
          .
        </p>
      )}
      <div className="space-y-2">
        {data?.results.map((r) => (
          <ReportCard key={r.id} report={r} />
        ))}
      </div>
    </section>
  );
}

function Assigned() {
  const { data, isLoading } = useAssignedReports();
  return (
    <section>
      <h1 className="mb-3 text-2xl font-bold">My rescues</h1>
      {isLoading && <p>Loading…</p>}
      {data?.results.length === 0 && (
        <p className="text-stone-600">
          You haven't claimed any reports.{" "}
          <Link to="/" className="font-semibold text-brand-700">
            Find dogs near you
          </Link>
          .
        </p>
      )}
      <div className="space-y-2">
        {data?.results.map((r) => (
          <ReportCard key={r.id} report={r} />
        ))}
      </div>
    </section>
  );
}
