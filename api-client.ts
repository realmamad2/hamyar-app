// src/lib/api-client.ts  —  patched version for the Capacitor APK.
//
// Replace the original src/lib/api-client.ts with this file before building.
//
// The only change vs. the original: BASE is now an ABSOLUTE URL read from
// NEXT_PUBLIC_API_BASE at build time, instead of the relative "/api/v1".
// Inside a Capacitor APK the app loads from `capacitor://localhost`, so a
// relative path would resolve against that fake origin and never reach the
// FastAPI server. The absolute URL points to your deployed FastAPI backend.
//
// Set the value at build time, e.g.:
//   NEXT_PUBLIC_API_BASE="https://api.your-domain.com/api/v1" bun run build
//
// If the env var is missing it falls back to the relative path so local
// `next dev` against a co-hosted backend still works.
import type { ApiError } from "@/lib/types";

const BASE = process.env.NEXT_PUBLIC_API_BASE || "/api/v1";

export const DEFAULT_HEADERS: Record<string, string> = {
  Accept: "application/json",
  "Content-Type": "application/json",
};

function persianMessage(status: number, fallback: string): string {
  switch (status) {
    case 0: return "خطای شبکه. اتصال اینترنت را بررسی کنید.";
    case 400: return fallback || "درخواست نامعتبر است.";
    case 401: return fallback || "ابتدا وارد شوید.";
    case 403: return fallback || "دسترسی یا سطح کافی نیست.";
    case 404: return fallback || "موردی پیدا نشد.";
    case 409: return fallback || "وضعیت درخواست تغییر کرده است.";
    case 422: return fallback || "اطلاعات واردشده نامعتبر است.";
    case 429: return "درخواست‌ها زیاد است. کمی بعد تلاش کنید.";
    case 500: return "خطای سرور. بعداً تلاش کنید.";
    default: return fallback || "خطای ناشناخته رخ داد.";
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      credentials: "include",
      headers: { ...DEFAULT_HEADERS, ...(options.headers as Record<string, string> | undefined) },
      ...options,
    });
  } catch {
    throw { status: 0, message: persianMessage(0, "") } as ApiError;
  }
  const isJson = res.headers.get("content-type")?.includes("application/json");
  const body = isJson ? await res.json().catch(() => ({})) : {};
  if (!res.ok) {
    throw { status: res.status, message: persianMessage(res.status, body?.message), errors: body?.errors } as ApiError;
  }
  return body as T;
}

export const apiGet = <T>(path: string) => api<T>(path, { method: "GET" });
export const apiPost = <T>(path: string, data?: unknown) =>
  api<T>(path, { method: "POST", body: data ? JSON.stringify(data) : undefined });
export const apiPatch = <T>(path: string, data?: unknown) =>
  api<T>(path, { method: "PATCH", body: data ? JSON.stringify(data) : undefined });
export const apiDelete = <T>(path: string) => api<T>(path, { method: "DELETE" });
