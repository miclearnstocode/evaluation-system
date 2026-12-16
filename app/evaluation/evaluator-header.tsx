"use client";

import Link from "next/link";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiFetch } from "../lib/api";

export default function EvaluatorHeader({ currentPage }: { currentPage: string }) {
  const router = useRouter();
  const showEvaluationsLink = currentPage !== "evaluations" && currentPage !== "form";
  const [loggingOut, setLoggingOut] = useState(false);
  const [error, setError] = useState("");

  async function signOut() {
    setError("");
    setLoggingOut(true);
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
      router.replace("/");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not sign out.");
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-2 px-3 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-5 sm:py-4">
        <Link href="/evaluation" className="flex min-w-0 items-center gap-3">
          <Image
            src="/capsu-logo.webp"
            alt="Capiz State University"
            width={44}
            height={44}
            className="size-10 shrink-0 rounded-lg object-contain sm:size-11"
          />
          <span>
            <span className="block font-semibold tracking-tight text-[#0C356A]">CAPSU Evaluation System</span>
            <span className="block text-xs text-slate-500">Evaluator</span>
          </span>
        </Link>
        <nav
          aria-label="Evaluator navigation"
          className="flex flex-wrap items-center justify-end gap-2 sm:gap-3"
        >
          <Link href="/report/" className="inline-flex min-h-11 items-center rounded-lg border border-slate-200 bg-white px-3 text-sm font-semibold text-teal-900 hover:bg-teal-50">
            Report an issue
          </Link>
          {showEvaluationsLink && (
            <Link
              href="/evaluation"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-teal-800 bg-teal-800 px-3.5 py-2 text-center text-sm font-semibold text-white shadow-sm transition hover:border-teal-950 hover:bg-teal-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 active:bg-teal-950"
            >
              <span aria-hidden="true" className="shrink-0 text-base leading-none">←</span>
              My Evaluations
            </Link>
          )}
          <button
            type="button"
            onClick={signOut}
            disabled={loggingOut}
            aria-busy={loggingOut}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-red-200 bg-white px-3.5 py-2 text-sm font-semibold text-red-700 shadow-sm transition hover:border-red-300 hover:bg-red-50 hover:text-red-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700 active:bg-red-100 disabled:cursor-wait disabled:opacity-60"
          >
            <svg aria-hidden="true" className="size-4 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
              <path d="M10 17l5-5-5-5m5 5H3m9-8h6a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-6" />
            </svg>
            {loggingOut ? "Signing out…" : "Sign out"}
          </button>
        </nav>
      </div>
      {error && (
        <p role="alert" className="mx-auto max-w-6xl px-5 pb-3 text-sm text-red-700">
          {error}
        </p>
      )}
    </header>
  );
}
