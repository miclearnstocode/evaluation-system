"use client";

import AdminLoadingSkeleton from "../../components/admin-loading-skeleton";
import { useEffect, useState } from "react";
import IssueReportList, { type IssueReport, type IssueStatus } from "../../components/issue-report-list";
import { apiFetch } from "../../lib/api";

type ReportsPage = { items: IssueReport[]; total: number; page: number; page_count: number };
type ReportLoad = { key: string; data: ReportsPage } | { key: string; error: string };

const controlClass = "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm";
const buttonClass = controlClass + " hover:bg-slate-50 disabled:opacity-40";

export default function AdminIssueReportsPage() {
  const [load, setLoad] = useState<ReportLoad | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);

  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(5);

  const invalidRange = Boolean(from && to && from > to);
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  const query = params.toString();
  const key = `${query}&attempt=${loadAttempt}`;
  const current = load?.key === key ? load : null;
  const reports = current && "data" in current ? current.data : null;
  const error = current && "error" in current ? current.error : "";

  useEffect(() => {
    if (invalidRange) return;
    const controller = new AbortController();
    apiFetch<ReportsPage>(`/api/admin/issue-reports?${query}`, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setLoad({ key, data }); })
      .catch((problem: unknown) => {
        if (!controller.signal.aborted) {
          setLoad({ key, error: problem instanceof Error ? problem.message : "Reports could not be loaded." });
        }
      });
    return () => controller.abort();
  }, [invalidRange, key, query]);

  async function updateStatus(id: number, status: IssueStatus) {
    const updated = await apiFetch<{ status: IssueStatus }>(`/api/admin/issue-reports/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    setLoad((current) => current && "data" in current
      ? { ...current, data: { ...current.data, items: current.data.items.map((report) =>
          report.id === id ? { ...report, status: updated.status } : report) } }
      : current);
  }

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
        {invalidRange ? <p role="alert" className="text-sm text-red-800">Choose an end date on or after the start date.</p>
          : error ? (
            <div className="space-y-2 text-sm text-red-800">
              <p role="alert">{error}</p>
              <button type="button" className="font-semibold text-capsu-blue underline"
                onClick={() => setLoadAttempt((attempt) => attempt + 1)}>
                Try again
              </button>
            </div>
          ) : !reports ? <AdminLoadingSkeleton label="Loading issue reports…" className="p-4" />
            : reports.total === 0 && (from || to) ? <p role="status" className="text-sm text-slate-600">No reports match these dates.</p>
              : <IssueReportList reports={reports.items} onStatusChange={updateStatus} />}
      </div>

      {reports && reports.total > 0 && (
        <nav aria-label="Issue report pages" className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-3 text-sm text-slate-700 sm:px-7">
          <span aria-live="polite">Page {reports.page} of {reports.page_count} · {reports.total} {reports.total === 1 ? "report" : "reports"}</span>
          <div className="flex gap-2">
            <button type="button" className={buttonClass} disabled={reports.page === 1}
              onClick={() => setPage(reports.page - 1)}>Previous</button>
            <button type="button" className={buttonClass} disabled={reports.page === reports.page_count}
              onClick={() => setPage(reports.page + 1)}>Next</button>
          </div>
        </nav>
      )}
    </section>
  );
}
