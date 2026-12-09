export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(message: string, status: number, code = "ERROR", details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let inMemoryCsrf: string | null = null;

export function setCsrfToken(token: string | null) {
  inMemoryCsrf = token;
}

export function getCsrfCookie(): string | null {
  if (inMemoryCsrf) return inMemoryCsrf;
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)sf_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { isFormData?: boolean } = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (!options.isFormData && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCsrfCookie();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      method,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "Unable to reach STUDYFORGE AI server. Please check your connection.",
      0,
      "NETWORK_ERROR"
    );
  }

  const text = await res.text();
  let json: {
    success?: boolean;
    message?: string;
    data?: T;
    error?: { code?: string; details?: unknown };
  } = {};
  try {
    json = text ? JSON.parse(text) : {};
  } catch {
    if (!res.ok) {
      throw new ApiError(`Server error (${res.status})`, res.status, "SERVER_ERROR");
    }
  }

  if (!res.ok || json.success === false) {
    throw new ApiError(
      json.message || `Request failed (${res.status})`,
      res.status,
      json.error?.code || "API_ERROR",
      json.error?.details
    );
  }

  return json.data as T;
}

export function formatDurationSeconds(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || sec < 0) return "";
  const hrs = Math.floor(sec / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  const rem = sec % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }
  return `${mins}:${String(rem).padStart(2, "0")}`;
}
