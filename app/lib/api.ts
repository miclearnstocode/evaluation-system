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

let slowRequests = 0;
const connectionListeners = new Set<() => void>();

export function subscribeToConnectionStatus(listener: () => void) {
  connectionListeners.add(listener);
  return () => {
    connectionListeners.delete(listener);
  };
}

export function hasSlowRequests() {
  return slowRequests > 0;
}

function trackRequest() {
  let slow = false;
  const update = () => connectionListeners.forEach((listener) => listener());
  const markSlow = () => {
    if (slow) return;
    slow = true;
    slowRequests++;
    update();
  };
  const timer = setTimeout(markSlow, 2000);

  return {
    markSlow,
    finish() {
      clearTimeout(timer);
      if (!slow) return;
      slowRequests--;
      update();
    },
  };
}

function waitForRetry(delay: number, signal?: AbortSignal | null) {
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason);
      return;
    }

    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", abort);
      resolve();
    }, delay);

    function abort() {
      clearTimeout(timer);
      reject(signal?.reason);
    }

    signal?.addEventListener("abort", abort, { once: true });
  });
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const readOnly = method === "GET" || method === "HEAD";
  const canRetry = readOnly && typeof window !== "undefined";
  const progress = typeof window === "undefined" ? undefined : trackRequest();
  let retryDelay = 1000;

  try {
    while (true) {
      try {
        const response = await fetch(apiUrl(path), {
          ...init,
          cache: "no-store",
          credentials: "include",
          headers: {
            ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
            ...init.headers,
          },
        });

        const body: unknown = await response.json().catch((error: unknown) => {
          if (init.signal?.aborted || (response.ok && error instanceof TypeError)) throw error;
          return {};
        });
        if (!response.ok) {
          const message =
            typeof body === "object" && body !== null && "error" in body
              ? (body as ApiResponse).error
              : undefined;
          throw new ApiRequestError(message ?? "The request could not be completed.", response.status);
        }
        return body as T;
      } catch (error) {
        if (init.signal?.aborted) throw error;
        const transportError = error instanceof TypeError;
        const gatewayError = error instanceof ApiRequestError && (error.status === 502 || error.status === 504);
        if (!transportError && !(canRetry && gatewayError)) throw error;
        if (!canRetry) {
          throw new Error(readOnly
            ? "The connection was interrupted. Please try again."
            : "The connection was interrupted before we could confirm the result. Check whether your change was saved before trying again.");
        }
        progress?.markSlow();
        await waitForRetry(retryDelay, init.signal);
        retryDelay = Math.min(retryDelay * 2, 10000);
      }
    }
  } finally {
    progress?.finish();
  }
}
