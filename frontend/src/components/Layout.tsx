import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router";
import { api, errorMessage } from "../api/client";
import { useRescueReviews } from "../api/reports";
import { useAuth } from "../lib/auth";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium ${isActive ? "bg-brand-100 text-brand-700" : "text-stone-700 hover:bg-stone-100"}`;

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-[1100] border-b border-stone-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2">
          <Link to="/" className="mr-2 flex items-center gap-2 text-lg font-bold text-brand-700">
            <span aria-hidden>🐕</span> Rescue Dog
          </Link>
          <nav className="flex flex-1 items-center gap-1 overflow-x-auto">
            <NavLink to="/" end className={navClass}>
              Map
            </NavLink>
            {user && (
              <NavLink to="/my-reports" className={navClass}>
                {user.is_verified_rescuer ? "My rescues" : "My reports"}
              </NavLink>
            )}
            {user?.is_staff && <ReviewsLink />}
          </nav>
          <Link
            to="/report/new"
            className="hidden min-h-10 items-center rounded-lg bg-brand-600 px-3 text-sm font-semibold text-white hover:bg-brand-700 sm:inline-flex"
          >
            Report a dog
          </Link>
          {user ? (
            <button
              onClick={async () => {
                await logout();
                navigate("/");
              }}
              className="rounded-lg px-3 py-2 text-sm text-stone-600 hover:bg-stone-100"
            >
              Log out
            </button>
          ) : (
            <NavLink to="/login" className={navClass}>
              Log in
            </NavLink>
          )}
        </div>
        {user && !user.email_verified && <VerifyBanner />}
      </header>
      <main className="flex flex-1 flex-col">
        <Outlet />
      </main>
      <Link
        to="/report/new"
        className="fixed right-4 bottom-4 z-[1100] inline-flex min-h-12 items-center rounded-full bg-brand-600 px-5 font-semibold text-white shadow-lg sm:hidden"
      >
        + Report a dog
      </Link>
    </div>
  );
}

function ReviewsLink() {
  const { data } = useRescueReviews();
  const count = data?.count ?? 0;
  return (
    <NavLink to="/rescue-reviews" className={navClass}>
      Rescues to check
      {count > 0 && (
        <span className="ml-1.5 rounded-full bg-amber-500 px-1.5 py-0.5 text-xs font-bold text-stone-950">{count}</span>
      )}
    </NavLink>
  );
}

function VerifyBanner() {
  const [msg, setMsg] = useState("");
  return (
    <div className="bg-amber-50 px-4 py-2 text-center text-sm text-amber-900">
      Check your email to verify your account before posting reports.{" "}
      <button
        className="font-semibold underline"
        onClick={async () => {
          try {
            const res = await api.post<{ detail: string }>("/auth/verify-email/resend/");
            setMsg(res.data.detail);
          } catch (e) {
            setMsg(errorMessage(e));
          }
        }}
      >
        Resend link
      </button>
      {msg && <span className="ml-2">{msg}</span>}
    </div>
  );
}
