"use client";

import { useEffect, useState } from "react";
import IssueReportList, { type IssueReport } from "../../components/issue-report-list";
import { apiFetch } from "../../lib/api";

export default function AdminIssueReportsPage() {
  const [reports, setReports] = useState<IssueReport[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<{ items: IssueReport[] }>("/api/admin/issue-reports", { signal: controller.signal })
      .then(({ items }) => { if (!controller.signal.aborted) setReports(items); })
      .catch((problem: unknown) => {
        if (!controller.signal.aborted) setError(problem instanceof Error ? problem.message : "Reports could not be loaded.");
      });
    return () => controller.abort();
  }, []);

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <header className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
        <h1 className="text-2xl font-bold tracking-tight text-[#15324C]">Issue Reports</h1>
        <p className="mt-2 text-sm text-slate-600">Open a report to read the issue and see who submitted it.</p>
      </header>
      {error ? <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</p>
        : reports ? <IssueReportList reports={reports} />
          : <p role="status" className="text-sm text-slate-600">Loading issue reports…</p>}
    </div>
  );
}
