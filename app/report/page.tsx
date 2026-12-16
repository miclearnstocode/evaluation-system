"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import GoogleSignIn from "../components/google-sign-in";
import PublicHeader from "../components/public-header";
import AuthBuilding from "../components/auth-building";
import { apiFetch, ApiRequestError } from "../lib/api";

const field = "mt-1.5 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm focus:outline-2 focus:outline-teal-600";

export default function ReportPage() {
  const router = useRouter();
  const [signedIn, setSignedIn] = useState(false);
  const [signedOut, setSignedOut] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const completeProfile = useCallback(() => router.replace("/register/?next=report"), [router]);
  const showReportForm = useCallback(() => {
    setSignedIn(true);
    setSignedOut(false);
    setError("");
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/api/auth/me", { signal: controller.signal })
      .then(() => { if (!controller.signal.aborted) setSignedIn(true); })
      .catch((problem: unknown) => {
        if (controller.signal.aborted) return;
        if (problem instanceof ApiRequestError && problem.status === 401) setSignedOut(true);
        else setError(problem instanceof Error ? problem.message : "Sign-in could not be checked.");
      });
    return () => controller.abort();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { id } = await apiFetch<{ id: number }>("/api/issue-reports", {
        method: "POST", body: data,
      });
      form.reset();
      setNotice(`Report #${id} was submitted.`);
    } catch (problem) {
      if (problem instanceof ApiRequestError && problem.status === 401) setSignedOut(true);
      setError(problem instanceof Error ? problem.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative isolate min-h-screen bg-linear-to-br from-slate-50 via-white to-teal-50/40 text-slate-900">
      <AuthBuilding />
      <PublicHeader current="/report/" />
      <div className="mx-auto max-w-5xl space-y-5 px-4 py-6 sm:px-6 sm:py-10">
        <section className="rounded-3xl bg-linear-to-br from-capsu-banner-start to-capsu-banner-end p-6 text-white sm:p-8">
          <h1 className="text-3xl font-bold tracking-tight">Report an issue</h1>
          <p className="mt-2 text-sm leading-6 text-teal-50">Report a bug or error, raise a concern, or suggest an improvement.</p>
        </section>
        {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        {signedOut ? (
          <section className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 className="font-bold text-[#0C356A]">Sign in to file a report</h2>
            <p className="mt-2 text-sm text-slate-600">Use your portal account to submit an issue.</p>
            <div className="mt-4 max-w-sm">
              <GoogleSignIn onProfile={completeProfile} onAuthenticated={showReportForm} />
            </div>
          </section>
        ) : signedIn ? (
          <div className="mx-auto w-full max-w-2xl">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="font-bold text-[#0C356A]">File a report</h2>
              <form className="mt-4 space-y-4" onSubmit={submit}>
                <fieldset disabled={busy} className="space-y-4">
                  <label className="block text-sm font-semibold">Issue type
                    <select name="category" className={field} defaultValue="bug">
                      <option value="bug">Bug</option>
                      <option value="error">Error</option>
                      <option value="concern">Concern</option>
                      <option value="recommendation">Recommendation</option>
                    </select>
                  </label>
                  <label className="block text-sm font-semibold">Subject
                    <input name="title" className={field} required maxLength={120} />
                  </label>
                  <label className="block text-sm font-semibold">What happened?
                    <textarea name="description" className={field} rows={6} required maxLength={4000} aria-describedby="report-help" />
                  </label>
                  <p id="report-help" className="text-xs leading-5 text-slate-600">Include the page, what you were doing, and any error message. Keep passwords and evaluation answers out of your report.</p>
                  <label className="block text-sm font-semibold">Image or screenshot <span className="font-normal text-slate-600">(optional)</span>
                    <input type="file" name="image" accept="image/png,image/jpeg,image/webp" className={field} aria-describedby="report-image-help" />
                  </label>
                  <p id="report-image-help" className="text-xs text-slate-600">PNG, JPEG, or WebP up to 5 MB. Crop out any personal details or evaluation answers.</p>
                </fieldset>
                <button type="submit" disabled={busy} className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal-800 px-4 text-sm font-semibold text-white hover:bg-teal-900 disabled:cursor-wait disabled:opacity-75">
                  {busy && <span aria-hidden="true" className="size-4 rounded-full border-2 border-current border-r-transparent motion-safe:animate-spin" />}
                  {busy ? "Submitting…" : "Submit report"}
                </button>
              </form>
              <div role="status">
                {busy && <p className="mt-3 text-sm text-slate-600">Sending your report. Please wait.</p>}
                {notice && <p className="mt-3 rounded-xl border border-teal-200 bg-teal-50 p-3 text-sm font-medium text-teal-900">{notice}</p>}
              </div>
            </section>
          </div>
        ) : !error && <p role="status" className="text-sm text-slate-600">Checking sign-in…</p>}
      </div>
    </main>
  );
}
