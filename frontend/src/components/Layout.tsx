import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { api, errorMessage } from "../api/client";
import { useRescueReviews } from "../api/reports";
import { ClipboardList, LogIn, LogOut, MailWarning, Map as MapIcon, Plus, ShieldCheck } from "lucide-react";
import { LogoMark, buttonClass } from "./ui";
import { useAuth } from "../lib/auth";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex h-9 items-center gap-2 rounded-lg px-2.5 text-sm font-medium transition-colors [&_svg]:h-4 [&_svg]:w-4 ${
    isActive ? "bg-ink/[0.06] text-ink" : "text-ink-3 hover:bg-ink/[0.04] hover:text-ink"
  }`;

/** Label hidden on phones (icon only) but kept for screen readers. */
const NavLabel = ({ children }: { children: string }) => <span className="sr-only sm:not-sr-only">{children}</span>;

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const initials = user
    ? ((user.first_name[0] ?? "") + (user.last_name[0] ?? "")).toUpperCase() || user.email[0].toUpperCase()
    : "";

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-[1100] border-b border-line bg-card/90 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-1 px-3 sm:gap-2 sm:px-4">
          <Link to="/" className="mr-1 flex items-center gap-2.5 rounded-lg sm:mr-3" aria-label="Rescue Dog home">
            <LogoMark className="h-8 w-8" />
            <span className="hidden text-[0.9375rem] font-semibold tracking-tight text-ink sm:inline">Rescue Dog</span>
          </Link>
          <nav className="flex flex-1 items-center gap-0.5" aria-label="Main">
            <NavLink to="/" end className={navClass}>
              <MapIcon aria-hidden />
              <NavLabel>Map</NavLabel>
            </NavLink>
            {user && (
              <NavLink to="/my-reports" className={navClass}>
                <ClipboardList aria-hidden />
                <NavLabel>{user.is_verified_rescuer ? "My rescues" : "My reports"}</NavLabel>
              </NavLink>
            )}
            {user?.is_staff && <ReviewsLink />}
          </nav>
          <div className="hidden sm:block">
            <Link to="/report/new" className={buttonClass("primary", "sm")}>
              <Plus aria-hidden strokeWidth={2.5} />
              Report a dog
            </Link>
          </div>
          {user ? (
            <div className="ml-1 flex items-center gap-1">
              <span
                className="grid h-8 w-8 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700 ring-1 ring-brand-200"
                title={user.email}
              >
                {initials}
              </span>
              <button
                onClick={async () => {
                  await logout();
                  navigate("/");
                }}
                className={buttonClass("ghost", "sm") + " !px-2"}
                aria-label="Log out"
                title="Log out"
              >
                <LogOut aria-hidden />
              </button>
            </div>
          ) : (
            <NavLink to="/login" className={navClass}>
              <LogIn aria-hidden />
              Log in
            </NavLink>
          )}
        </div>
        {user && !user.email_verified && <VerifyBanner />}
      </header>
      <main className="flex flex-1 flex-col">
        <Outlet />
      </main>
      {pathname !== "/report/new" && (
      <Link
        to="/report/new"
        className="fixed right-4 bottom-4 z-[1100] inline-flex min-h-12 items-center gap-2 rounded-full bg-brand-600 pr-5 pl-4 font-semibold text-white shadow-float transition-transform active:scale-[0.97] sm:hidden"
      >
        <Plus className="h-5 w-5" strokeWidth={2.5} aria-hidden />
        Report a dog
      </Link>
      )}
    </div>
  );
}

function ReviewsLink() {
  const { data } = useRescueReviews();
  const count = data?.count ?? 0;
  return (
    <NavLink to="/rescue-reviews" className={navClass}>
      <ShieldCheck aria-hidden />
      <NavLabel>Rescues to check</NavLabel>
      {count > 0 && (
        <span className="grid h-5 min-w-5 place-items-center rounded-full bg-pending px-1.5 text-[0.6875rem] font-semibold text-white tabular-nums">
          {count}
        </span>
      )}
    </NavLink>
  );
}

function VerifyBanner() {
  const [msg, setMsg] = useState("");
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1 border-t border-line bg-pending-50 px-4 py-2 text-center text-sm text-[#6b4204]">
      <MailWarning className="h-4 w-4 flex-none" aria-hidden />
      <span>Verify your email before posting reports.</span>
      <button
        className="font-semibold underline underline-offset-2"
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
      {msg && <span>{msg}</span>}
    </div>
  );
}
