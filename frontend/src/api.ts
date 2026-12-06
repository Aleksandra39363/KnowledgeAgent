// Thin API client. Same-origin cookies carry the session; every state-changing request sends
// the anti-forgery header and the per-session CSRF token. The server enforces everything.
let csrf: string | null = null;
export const setCsrf = (t: string | null) => { csrf = t; };

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-Requested-With"] = "kgp";
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(path, { method, headers, credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.details) && data.details.length ? `: ${data.details[0].message}` : "";
    throw new ApiError(res.status, (data.error || `Request failed (${res.status})`) + detail);
  }
  return data as T;
}

export const api = {
  get: <T,>(path: string) => call<T>("GET", path),
  post: <T,>(path: string, body: unknown = {}) => call<T>("POST", path, body),
  patch: <T,>(path: string, body: unknown) => call<T>("PATCH", path, body),
};

export const qs = (params: Record<string, string | number | undefined>) =>
  Object.entries(params).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) =>
    `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&");
