"use client";

import { useEffect, useState } from "react";
import IssueReportList, { type IssueReport } from "../../components/issue-report-list";
import { apiFetch } from "../../lib/api";

const reportDate = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Manila",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
const controlClass = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm";
const buttonClass = controlClass + " hover:bg-slate-50 disabled:opacity-40";

export default function AdminIssueReportsPage() {
  const [reports, setReports] = useState<IssueReport[] | null>(null);
  const [error, setError] = useState("");

  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(5);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<{ items: IssueReport[] }>("/api/admin/issue-reports", { signal: controller.signal })
      .then(({ items }) => { if (!controller.signal.aborted) setReports(items); })
      .catch((problem: unknown) => {
        if (!controller.signal.aborted) setError(problem instanceof Error ? problem.message : "Reports could not be loaded.");
      });
    return () => controller.abort();
  }, []);

  const invalidRange = Boolean(from && to && from > to);
  const filtered = (reports ?? []).filter((report) => {
    if (invalidRange) return false;
    if (!from && !to) return true;
    const day = reportDate.format(new Date(report.created_at));
    return (!from || day >= from) && (!to || day <= to);
  });
  const pageCount = Math.max(1, Math.ceil(filtered.length / perPage));
  const offset = (page - 1) * perPage;

  return (
    <section aria-labelledby="issue-reports-title" className="mx-auto max-w-5xl overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <header className="space-y-4 border-b border-slate-200 p-5 sm:px-7">
        <h1 id="issue-reports-title" className="text-2xl font-bold tracking-tight text-[#0C356A]">Issue Reports</h1>
        <div className="flex flex-wrap items-end gap-3 text-sm text-slate-700">
          <label className="grid gap-1">
            From date
            <input type="date" className={controlClass} value={from}
              onChange={(event) => { setFrom(event.target.value); setPage(1); }} />
          </label>
          <label className="grid gap-1">
            To date
            <input type="date" className={controlClass} value={to}
              onChange={(event) => { setTo(event.target.value); setPage(1); }} />
          </label>
          {(from || to) && (
            <button type="button" className={buttonClass}
              onClick={() => { setFrom(""); setTo(""); setPage(1); }}>Clear dates</button>
          )}
          <label className="grid gap-1 sm:ml-auto">
            Reports per page
            <select className={controlClass} value={perPage}
              onChange={(event) => { setPerPage(Number(event.target.value)); setPage(1); }}>
              {[5, 10, 25].map((size) => <option key={size} value={size}>{size}</option>)}
            </select>
          </label>
        </div>
      </header>

      <div key={JSON.stringify([page, perPage, from, to])} role="region" aria-label="Report list" tabIndex={0}
        className="max-h-[clamp(12rem,55dvh,32rem)] overflow-y-auto p-5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 sm:px-7">
        {error ? <p role="alert" className="text-sm text-red-800">{error}</p>
          : !reports ? <p role="status" className="text-sm text-slate-600">Loading issue reports…</p>
            : invalidRange ? <p role="alert" className="text-sm text-red-800">Choose an end date on or after the start date.</p>
              : filtered.length === 0 && (from || to) ? <p role="status" className="text-sm text-slate-600">No reports match these dates.</p>
                : <IssueReportList reports={filtered.slice(offset, offset + perPage)} />}
      </div>

      {filtered.length > 0 && (
        <nav aria-label="Issue report pages" className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-3 text-sm text-slate-700 sm:px-7">
          <span aria-live="polite">Page {page} of {pageCount} · {filtered.length} {filtered.length === 1 ? "report" : "reports"}</span>
          <div className="flex gap-2">
            <button type="button" className={buttonClass} disabled={page === 1}
              onClick={() => setPage(page - 1)}>Previous</button>
            <button type="button" className={buttonClass} disabled={page === pageCount}
              onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </nav>
      )}
    </section>
  );
}
