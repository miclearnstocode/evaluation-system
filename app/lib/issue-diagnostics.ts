export type DiagnosticOperation =
  | "sign_in"
  | "google_sign_in"
  | "target_list"
  | "survey_load"
  | "submission"
  | "submission_confirmation";
type DiagnosticFailure =
  | "connection"
  | "timeout"
  | "server"
  | "offline"
  | "gateway_unavailable"
  | "service_unavailable"
  | "gateway_timeout"
  | "receipt_missing"
  | "confirmation_unauthorized"
  | "confirmation_rejected";

const pending = new Set<string>();
let sending = false;
let listening = false;

export async function flushDiagnostics(url: string) {
  if (typeof window === "undefined" || sending || !navigator.onLine || !pending.size) return;
  sending = true;
  try {
    for (const code of [...pending]) {
      const [operation, failure] = code.split(":");
      const response = await fetch(url, {
        method: "POST",
        credentials: "omit",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operation, failure }),
        signal: AbortSignal.timeout(5000),
      });
      if (response.ok || response.status === 400) pending.delete(code);
      else break;
    }
  } catch {
    // Keep the fixed codes in memory and try on reconnect or the next API request.
  } finally {
    sending = false;
  }
}

export function queueDiagnostic(url: string, operation: DiagnosticOperation, failure: DiagnosticFailure) {
  if (typeof window === "undefined") return;
  pending.add(`${operation}:${failure}`);
  if (!listening) {
    listening = true;
    window.addEventListener("online", () => { void flushDiagnostics(url); });
  }
  void flushDiagnostics(url);
}
