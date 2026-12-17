import { flushDiagnostics, queueDiagnostic, type DiagnosticOperation } from "./issue-diagnostics";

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
  return `${configuredApiBaseUrl ?? ""}${path}`;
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

function diagnosticOperation(path: string, method: string): DiagnosticOperation | undefined {
  const route = path.split("?")[0];
  if (method === "POST") {
    if (route === "/api/auth/login") return "sign_in";
    if (route === "/api/auth/google") return "google_sign_in";
    if (route === "/api/evaluator/submit") return "submission";
    if (route === "/api/evaluator/submission-receipt") return "submission_confirmation";
  }
  if (method === "GET") {
    if (route === "/api/auth/google/config") return "google_sign_in";
    if (route === "/api/evaluator/targets") return "target_list";
    if (/^\/api\/evaluator\/targets\/\d+\/form$/.test(route)) return "survey_load";
  }
}

export function reportGoogleLoadFailure() {
  queueDiagnostic(apiUrl("/api/issue-reports/diagnostics"), "google_sign_in", "connection");
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const readOnly = method === "GET" || method === "HEAD";
  const canRetry = readOnly && typeof window !== "undefined";
  const progress = typeof window === "undefined" ? undefined : trackRequest();
  const budget = canRetry ? AbortSignal.timeout(20000) : undefined;
  const signal = budget && init.signal ? AbortSignal.any([init.signal, budget]) : budget ?? init.signal;
  let retries = 0;
  const diagnosticsUrl = apiUrl("/api/issue-reports/diagnostics");
  void flushDiagnostics(diagnosticsUrl);

  try {
    while (true) {
      try {
        const response = await fetch(apiUrl(path), {
          ...init,
          signal,
            cache: init.cache ?? (
            method === "GET" && path.split("?")[0] === "/api/announcements"
              ? "default"
              : "no-store"
          ),
          credentials: "include",
          headers: {
            ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
            ...init.headers,
          },
        });

        const body: unknown = await response.json().catch((error: unknown) => {
          if (signal?.aborted || (response.ok && error instanceof TypeError)) throw error;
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
        if (signal?.aborted) throw error;
        const transportError = error instanceof TypeError;
        const retryableServerError =
          error instanceof ApiRequestError && [502, 503, 504].includes(error.status);
        if (!transportError && !(canRetry && retryableServerError)) throw error;
        if (!canRetry) {
          throw new Error(readOnly
            ? "The connection was interrupted. Please try again."
            : "The connection was interrupted before we could confirm the result. Check whether your change was saved before trying again.");
        }
        progress?.markSlow();
        if (retries === 3) {
          const message = "The request could not be loaded. Check your connection and try again.";
          throw error instanceof ApiRequestError ? new ApiRequestError(message, error.status) : new Error(message);
        }
        await waitForRetry(1000 * 2 ** retries, signal);
        retries++;
      }
    }
  } catch (error) {
    const operation = diagnosticOperation(path, method);
    if (operation && (!init.signal?.aborted || init.signal.reason?.name === "TimeoutError")) {
      if (signal?.reason?.name === "TimeoutError" || (error instanceof ApiRequestError && error.status === 408)) {
        queueDiagnostic(diagnosticsUrl, operation, "timeout");
      } else if (error instanceof ApiRequestError) {
        if (error.status >= 500) {
          const cause = error.status === 502 ? "gateway_unavailable"
            : error.status === 503 ? "service_unavailable"
              : error.status === 504 ? "gateway_timeout" : "server";
          queueDiagnostic(diagnosticsUrl, operation, cause);
        }
      } else if (!signal?.aborted) {
        queueDiagnostic(diagnosticsUrl, operation, navigator.onLine ? "connection" : "offline");
      }
    }
    if (budget?.aborted && !init.signal?.aborted) {
      throw new Error("The request took too long. Check your connection and try again.");
    }
    throw error;
  } finally {
    progress?.finish();
  }
}

export function refreshWhileVisible(refresh: () => Promise<void>, interval: number) {
  let timer: number | undefined;
  let active = true;
  let requestPending = false;

  const schedule = () => {
    if (active && document.visibilityState === "visible") {
      timer = window.setTimeout(run, interval);
    }
  };

  const run = async () => {
    timer = undefined;
    if (!active || requestPending || document.visibilityState !== "visible") return;
    requestPending = true;
    try {
      await refresh();
    } finally {
      requestPending = false;
      schedule();
    }
  };

  const onVisibilityChange = () => {
    if (document.visibilityState === "hidden") {
      if (timer !== undefined) window.clearTimeout(timer);
      timer = undefined;
    } else if (!requestPending) {
      if (timer !== undefined) window.clearTimeout(timer);
      void run();
    }
  };

  document.addEventListener("visibilitychange", onVisibilityChange);
  schedule();
  return () => {
    active = false;
    if (timer !== undefined) window.clearTimeout(timer);
    document.removeEventListener("visibilitychange", onVisibilityChange);
  };
}

type SignInSession = { email: string; role: "evaluator" | "admin" | "super_admin" };

export async function signInRequest<T>(
  path: string,
  body: object,
  onSlow: () => void,
  sessionEmail: string | null,
  recover: (session: SignInSession) => T,
): Promise<T> {
  const slow = setTimeout(onSlow, 2500);
  const signal = AbortSignal.timeout(25000);
  try {
    return await apiFetch<T>(path, { method: "POST", body: JSON.stringify(body), signal });
  } catch (error) {
    if (!signal.aborted && error instanceof ApiRequestError && ![408, 502, 503, 504].includes(error.status)) {
      throw error;
    }
    onSlow();
    const session = await apiFetch<SignInSession>("/api/auth/me", {
      signal: AbortSignal.timeout(6000),
    }).catch(() => null);
    if (session && sessionEmail && session.email.toLowerCase() === sessionEmail.trim().toLowerCase()) {
      return recover(session);
    }
    throw new Error("Sign-in could not be confirmed. Check your connection and try again.");
  } finally {
    clearTimeout(slow);
  }
}
