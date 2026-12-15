"use client";

import { useSyncExternalStore } from "react";
import { hasSlowRequests, subscribeToConnectionStatus } from "../lib/api";

const serverSnapshot = () => false;

export default function ConnectionStatus() {
  const waiting = useSyncExternalStore(subscribeToConnectionStatus, hasSlowRequests, serverSnapshot);

  return (
    <div role="status" className="pointer-events-none fixed inset-x-4 bottom-4 z-40 flex justify-center">
      {waiting && (
        <div className="flex items-center gap-3 rounded-xl border border-teal-200 bg-white px-4 py-3 text-sm font-medium text-slate-800 shadow-lg">
          <span aria-hidden="true" className="size-4 shrink-0 rounded-full border-2 border-teal-200 border-t-teal-700 motion-safe:animate-spin" />
          Still loading. Waiting for a response.
        </div>
      )}
    </div>
  );
}
