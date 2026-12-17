"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../lib/api";

type NotificationSummary = { unread: number; latest_id: number };

const endpoint = "/api/admin/issue-reports/notifications";
const inbox = "/admin/issue-reports/";
const pushEndpoint = "/api/admin/issue-reports/push";

function applicationServerKey(encoded: string) {
  const base64 = encoded.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "=")), (character) => character.charCodeAt(0));
}

function saveSubscription(subscription: PushSubscription) {
  return apiFetch(pushEndpoint, {
    method: "POST", body: JSON.stringify(subscription.toJSON()), signal: AbortSignal.timeout(10000),
  });
}

export default function AdminIssueNotifications() {
  const [summary, setSummary] = useState<NotificationSummary | null>(null);
  const [pushKey, setPushKey] = useState<string | null>(null);
  const [subscription, setSubscription] = useState<PushSubscription | null>(null);
  const [changingAlerts, setChangingAlerts] = useState(false);
  const [message, setMessage] = useState("");
  const [marking, setMarking] = useState(false);
  const readThrough = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let pending = false;
    const load = async () => {
      if (pending || controller.signal.aborted) return;
      pending = true;
      try {
        const data = await apiFetch<NotificationSummary>(endpoint, {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
        });
        if (!controller.signal.aborted && (!data.unread || data.latest_id > readThrough.current)) {
          setSummary(data);
        }
      } catch {
        // The next refresh retries without interrupting the admin’s work.
      } finally {
        pending = false;
        if (!controller.signal.aborted) timer = window.setTimeout(load, 60000);
      }
    };
    function refreshOnReturn() {
      if (document.visibilityState !== "visible" || pending) return;
      window.clearTimeout(timer);
      void load();
    }
    void load();
    document.addEventListener("visibilitychange", refreshOnReturn);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refreshOnReturn);
    };
  }, []);

  useEffect(() => {
    if (!window.isSecureContext || !("Notification" in window) || !("PushManager" in window) || !("serviceWorker" in navigator)) return;
    const controller = new AbortController();
    apiFetch<{ public_key: string | null }>(pushEndpoint, { signal: controller.signal })
      .then(async ({ public_key }) => {
        if (controller.signal.aborted || !public_key) return;
        setPushKey(public_key);
        const registration = await navigator.serviceWorker.getRegistration("/admin/");
        const existing = await registration?.pushManager.getSubscription();
        if (existing && !controller.signal.aborted && Notification.permission === "granted") {
          await saveSubscription(existing);
          if (!controller.signal.aborted) setSubscription(existing);
        }
      }).catch(() => {
        if (!controller.signal.aborted) setMessage("Background alerts could not be checked.");
      });
    return () => controller.abort();
  }, []);

  async function toggleBackgroundAlerts() {
    if (!pushKey || changingAlerts) return;
    setChangingAlerts(true);
    setMessage("");
    try {
      if (subscription) {
        await apiFetch(pushEndpoint, {
          method: "DELETE", body: JSON.stringify({ endpoint: subscription.endpoint }), signal: AbortSignal.timeout(10000),
        });
        await subscription.unsubscribe();
        setSubscription(null);
      } else {
        if (await Notification.requestPermission() !== "granted") {
          setMessage("Allow notifications in your browser to enable background alerts.");
          return;
        }
        await navigator.serviceWorker.register("/issue-push-worker.js", { scope: "/admin/", updateViaCache: "none" });
        const registration = await navigator.serviceWorker.ready;
        const device = await registration.pushManager.getSubscription() ?? await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: applicationServerKey(pushKey),
        });
        await saveSubscription(device);
        setSubscription(device);
      }
    } catch {
      setMessage("Background alerts could not be updated. Try again.");
    } finally {
      setChangingAlerts(false);
    }
  }

  async function markRead() {
    if (!summary?.latest_id || marking) return;
    setMarking(true);
    setMessage("");
    try {
      await apiFetch(endpoint + "/read", {
        method: "POST",
        body: JSON.stringify({ through_id: summary.latest_id }),
        signal: AbortSignal.timeout(10000),
      });
      readThrough.current = Math.max(readThrough.current, summary.latest_id);
      setSummary((current) => current && current.latest_id <= readThrough.current
        ? { unread: 0, latest_id: 0 } : current);
    } catch {
      setMessage("Could not mark reports as read. Try again.");
    } finally {
      setMarking(false);
    }
  }

  const unread = summary?.unread ?? 0;
  return (
    <details className="relative">
      <summary aria-label={`Issue notifications, ${unread} unread`}
        className="relative grid size-10 cursor-pointer list-none place-items-center rounded-xl border border-slate-200 bg-white text-capsu-deep-blue hover:bg-slate-50 [&::-webkit-details-marker]:hidden">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="size-5">
          <path strokeLinecap="round" strokeLinejoin="round" d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0" />
        </svg>
        {unread > 0 && <span aria-hidden="true" className="absolute -right-1.5 -top-1.5 min-w-5 rounded-full bg-capsu-blue px-1 text-center text-xs font-semibold leading-5 text-white">{unread > 99 ? "99+" : unread}</span>}
      </summary>
      <span className="sr-only" role="status">{summary ? `${unread} unread issue reports` : ""}</span>
      <div className="absolute right-0 z-50 mt-2 w-64 max-w-[85vw] space-y-3 rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-lg">
        <p className="font-semibold text-capsu-deep-blue">Issue notifications</p>
        <p className="text-slate-600">{summary ? `${unread} unread issue ${unread === 1 ? "report" : "reports"}` : "Checking for issue reports…"}</p>
        <div className="flex flex-wrap gap-3">
          <Link href={inbox} className="font-semibold text-capsu-blue underline">Open Issue Reports</Link>
          {unread > 0 && <button type="button" disabled={marking} onClick={() => void markRead()} className="text-slate-700 underline disabled:opacity-50">Mark as read</button>}
        </div>
        {pushKey && (
          <button type="button" disabled={changingAlerts} onClick={() => void toggleBackgroundAlerts()}
            className="font-semibold text-capsu-blue underline disabled:opacity-50">
            {subscription ? "Disable background alerts" : "Enable background alerts"}
          </button>
        )}
        {message && <p role="alert" className="text-xs text-red-700">{message}</p>}
      </div>
    </details>
  );
}
