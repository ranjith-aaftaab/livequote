// Thin HTTP client. The frontend holds no business logic and does no price arithmetic.
// v3: the browser talks to the API on the same site (Next rewrites /api to the backend), so the
// HttpOnly session cookie is sent and the CSRF token is echoed from the readable lq_csrf cookie.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "/api";

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(/(?:^|; )lq_csrf=([^;]*)/);
  return m?.[1] ? decodeURIComponent(m[1]) : "";
}

const AUTH_FREE = ["/login", "/setup", "/quote/", "/change/"];

function toLogin(): void {
  if (typeof window === "undefined") return;
  const here = window.location.pathname;
  if (AUTH_FREE.some((p) => here.startsWith(p))) return;
  window.location.href = `/login?next=${encodeURIComponent(here + window.location.search)}`;
}

function mutationHeaders(json: boolean): HeadersInit {
  const h: Record<string, string> = { "X-CSRF-Token": csrfToken() };
  if (json) h["Content-Type"] = "application/json";
  return h;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function parse<T>(res: Response): Promise<T> {
  if (res.status === 401) toLogin();
  if (!res.ok) {
    let detail = `Request failed (${res.status}).`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = "Some fields are missing or invalid.";
    } catch {
      // body was not JSON; keep the generic message
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export async function get<T>(path: string): Promise<T> {
  return parse<T>(await fetch(`${API}${path}`, { cache: "no-store", credentials: "include" }));
}

export async function send<T>(method: "POST" | "PATCH", path: string, body?: unknown): Promise<T> {
  return parse<T>(
    await fetch(`${API}${path}`, {
      method,
      credentials: "include",
      headers: mutationHeaders(true),
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

export async function sendForm<T>(path: string, form: FormData): Promise<T> {
  return parse<T>(
    await fetch(`${API}${path}`, {
      method: "POST",
      credentials: "include",
      headers: mutationHeaders(false),
      body: form,
    }),
  );
}

export type StepEvent = { step: string; status?: string; [key: string]: unknown };

// Server-Sent Events over fetch, so POST streams work too.
export async function stream(
  method: "GET" | "POST",
  path: string,
  onEvent: (e: StepEvent) => void,
): Promise<void> {
  const res = await fetch(`${API}${path}`, {
    method,
    credentials: "include",
    headers: method === "POST" ? mutationHeaders(false) : undefined,
  });
  if (res.status === 401) toLogin();
  if (!res.ok || !res.body) throw new ApiError("The step could not start. Try again.", res.status);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      if (part.startsWith("data: ")) onEvent(JSON.parse(part.slice(6)) as StepEvent);
    }
  }
}
