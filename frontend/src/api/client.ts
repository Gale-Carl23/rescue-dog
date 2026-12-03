import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

/**
 * Access token lives only in memory. The refresh token is an httpOnly cookie the
 * browser sends automatically to /api/v1/auth/token/refresh/ — page JS never sees it.
 */
let accessToken: string | null = null;
let refreshing: Promise<string | null> | null = null;
const listeners = new Set<(token: string | null) => void>();

export function setAccessToken(token: string | null) {
  accessToken = token;
  listeners.forEach((fn) => fn(token));
}

export function onAccessTokenChange(fn: (token: string | null) => void) {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export const api = axios.create({ baseURL: "/api/v1", withCredentials: true });

/** Single-flight refresh: concurrent 401s (or React StrictMode double effects) share one request. */
export function refreshAccessToken(): Promise<string | null> {
  if (!refreshing) {
    refreshing = axios
      .post<{ access: string }>("/api/v1/auth/token/refresh/", null, { withCredentials: true })
      .then((res) => {
        setAccessToken(res.data.access);
        return res.data.access;
      })
      .catch(() => {
        setAccessToken(null);
        return null;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    const isAuthCall = original?.url?.startsWith("/auth/token");
    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      const token = await refreshAccessToken();
      if (token) {
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      }
    }
    return Promise.reject(error);
  },
);

/** Turn a DRF error response into one readable sentence. */
export function errorMessage(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (!axios.isAxiosError(err)) return fallback;
  if (!err.response) return "Can't reach the server. Check your connection.";
  if (err.response.status === 429) return "Too many attempts. Please wait a bit and try again.";
  const data = err.response.data as unknown;
  if (typeof data === "string") return fallback;
  if (data && typeof data === "object") {
    const first = Object.entries(data as Record<string, unknown>)[0];
    if (first) {
      const [key, value] = first;
      const text = Array.isArray(value) ? String(value[0]) : String(value);
      return key === "detail" || key === "non_field_errors" ? text : `${key.replace(/_/g, " ")}: ${text}`;
    }
  }
  return fallback;
}
