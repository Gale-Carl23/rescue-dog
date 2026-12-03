import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, onAccessTokenChange, refreshAccessToken, setAccessToken } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  reloadUser: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const queryClient = useQueryClient();

  // API answers depend on who is asking (exact location, contact details, which buttons to show).
  // Pages can fetch before the session is restored from the cookie, so whenever the signed-in
  // user changes (restored, logged in, logged out), drop cached data and refetch as the new user.
  const userId = user?.id ?? null;
  const seenUser = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    if (loading) return;
    if (seenUser.current !== undefined && seenUser.current !== userId) queryClient.resetQueries();
    else if (seenUser.current === undefined && userId !== null) queryClient.resetQueries();
    seenUser.current = userId;
  }, [userId, loading, queryClient]);

  const reloadUser = useCallback(async () => {
    const res = await api.get<User>("/auth/me/");
    setUser(res.data);
  }, []);

  // On first load, try to restore the session from the refresh cookie.
  useEffect(() => {
    let cancelled = false;
    refreshAccessToken()
      .then(async (token) => {
        if (token && !cancelled) await reloadUser();
      })
      .catch(() => undefined)
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [reloadUser]);

  // If a refresh ever fails (session expired / logged out elsewhere), drop the user.
  useEffect(
    () =>
      onAccessTokenChange((token) => {
        if (!token) setUser(null);
      }),
    [],
  );

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<{ access: string; user: User }>("/auth/token/", { email, password });
    setAccessToken(res.data.access);
    setUser(res.data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout/");
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, logout, reloadUser }),
    [user, loading, login, logout, reloadUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
