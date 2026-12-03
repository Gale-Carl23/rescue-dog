import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, errorMessage } from "../api/client";
import { Button, ErrorNote, Field, LogoMark, Spinner, inputClass } from "../components/ui";
import { useAuth } from "../lib/auth";

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-[25rem] px-4 py-10 sm:py-16">
      <div className="rounded-2xl bg-card p-6 shadow-card sm:p-8">
        <LogoMark className="mb-5 h-10 w-10" />
        <h1 className="mb-6 text-[1.375rem] font-semibold">{title}</h1>
        {children}
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await login(String(form.get("email")), String(form.get("password")));
      navigate(params.get("next") || "/");
    } catch (err) {
      setError(errorMessage(err, "Wrong email or password."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Log in">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email">
          <input name="email" type="email" autoComplete="email" required className={inputClass} />
        </Field>
        <Field label="Password">
          <input name="password" type="password" autoComplete="current-password" required className={inputClass} />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <Button type="submit" disabled={busy} className="w-full">
          {busy && <Spinner />}
          {busy ? "Logging in…" : "Log in"}
        </Button>
      </form>
      <div className="mt-6 space-y-2 text-sm text-ink-3">
        <p>
          New here?{" "}
          <Link to="/register" className="font-semibold text-brand-700 underline-offset-2 hover:underline">
            Create an account
          </Link>
        </p>
        <p>
          <Link to="/forgot-password" className="font-semibold text-brand-700 underline-offset-2 hover:underline">
            Forgot your password?
          </Link>
        </p>
      </div>
    </Card>
  );
}

export function RegisterPage() {
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/auth/register/", Object.fromEntries(new FormData(e.currentTarget)));
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (done)
    return (
      <Card title="Check your email">
        <p className="text-ink-2">
          We sent you a link to verify your email address. After you click it,{" "}
          <Link to="/login" className="font-semibold text-brand-700 underline-offset-2 hover:underline">
            log in
          </Link>{" "}
          to start reporting.
        </p>
      </Card>
    );

  return (
    <Card title="Create an account">
      <form onSubmit={submit} className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <Field label="First name">
            <input name="first_name" autoComplete="given-name" required className={inputClass} />
          </Field>
          <Field label="Last name">
            <input name="last_name" autoComplete="family-name" className={inputClass} />
          </Field>
        </div>
        <Field label="Email">
          <input name="email" type="email" autoComplete="email" required className={inputClass} />
        </Field>
        <Field label="Phone (optional)" hint="Only shown to the rescuer who takes your report.">
          <input name="phone" type="tel" autoComplete="tel" className={inputClass} />
        </Field>
        <Field label="Password" hint="At least 8 characters, not too common.">
          <input name="password" type="password" autoComplete="new-password" required minLength={8} className={inputClass} />
        </Field>
        <ErrorNote>{error}</ErrorNote>
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Creating account…" : "Create account"}
        </Button>
      </form>
    </Card>
  );
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const { user, reloadUser } = useAuth();
  const [state, setState] = useState<"working" | "ok" | "error">("working");
  const [message, setMessage] = useState("");
  const sent = useRef(false);

  useEffect(() => {
    if (sent.current) return; // StrictMode runs effects twice in development
    sent.current = true;
    api
      .post("/auth/verify-email/", { uid: params.get("uid"), token: params.get("token") })
      .then(() => {
        setState("ok");
        if (user) reloadUser();
      })
      .catch((err) => {
        setState("error");
        setMessage(errorMessage(err));
      });
  }, [params, user, reloadUser]);

  return (
    <Card title="Email verification">
      {state === "working" && <p>Checking your link…</p>}
      {state === "ok" && (
        <p>
          Your email is verified.{" "}
          <Link to={user ? "/report/new" : "/login"} className="font-semibold text-brand-700 underline-offset-2 hover:underline">
            {user ? "Report a dog" : "Log in"}
          </Link>
        </p>
      )}
      {state === "error" && <ErrorNote>{message}</ErrorNote>}
    </Card>
  );
}

export function ForgotPasswordPage() {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    try {
      const res = await api.post<{ detail: string }>("/auth/password-reset/", {
        email: new FormData(e.currentTarget).get("email"),
      });
      setMessage(res.data.detail);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <Card title="Reset your password">
      {message ? (
        <p className="text-ink-2">{message}</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Field label="Email">
            <input name="email" type="email" required className={inputClass} />
          </Field>
          <ErrorNote>{error}</ErrorNote>
          <Button type="submit" className="w-full">
            Send reset link
          </Button>
        </form>
      )}
    </Card>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError("");
    try {
      const res = await api.post<{ detail: string }>("/auth/password-reset/confirm/", {
        uid: params.get("uid"),
        token: params.get("token"),
        new_password: new FormData(e.currentTarget).get("new_password"),
      });
      setMessage(res.data.detail);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <Card title="Choose a new password">
      {message ? (
        <p>
          {message}{" "}
          <Link to="/login" className="font-semibold text-brand-700 underline-offset-2 hover:underline">
            Log in
          </Link>
        </p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Field label="New password">
            <input name="new_password" type="password" autoComplete="new-password" required minLength={8} className={inputClass} />
          </Field>
          <ErrorNote>{error}</ErrorNote>
          <Button type="submit" className="w-full">
            Save password
          </Button>
        </form>
      )}
    </Card>
  );
}
