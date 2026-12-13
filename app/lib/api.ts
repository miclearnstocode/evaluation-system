type ApiResponse = {
  error?: string;
};

export class ApiRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export function apiUrl(path: string): string {
  const configuredApiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "");
  const localApiHost =
    typeof window !== "undefined" && window.location.hostname === "127.0.0.1" ? "127.0.0.1" : "localhost";
  const apiBaseUrl =
    configuredApiBaseUrl || (process.env.NODE_ENV === "development" ? `http://${localApiHost}:5000` : "");
  return `${apiBaseUrl}${path}`;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      cache: "no-store",
      credentials: "include",
      headers: {
        ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        "Cannot connect to the backend. Check NEXT_PUBLIC_API_BASE_URL in the frontend environment file.",
      );
    }
    throw error;
  }

  const body: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      typeof body === "object" && body !== null && "error" in body
        ? (body as ApiResponse).error
        : undefined;
    throw new ApiRequestError(message ?? "The request could not be completed.", response.status);
  }
  return body as T;
}
