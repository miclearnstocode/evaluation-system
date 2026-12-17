"use client";

import AdminLoadingSkeleton from "../../components/admin-loading-skeleton";
import { useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

const roleLabels: Record<string, string> = {
  teaching_faculty: "Teaching / Faculty",
  non_teaching_staff: "Non-Teaching / Administrative Staff",
  student_leader: "Student Leader",
  campus_administrator_satellite_director: "Campus Administrator / Satellite College Director",
  director: "Director",
  vice_president: "Vice President",
};

type Cycle = { id: number; name: string; status: string };
type Participation = {
  id: number;
  target_name: string;
  evaluator_roles: string[];
  eligible: number;
  submitted: number;
  percent: number;
};

type SortField = "target_name" | "eligible" | "submitted" | "percent";
type SortOrder = "asc" | "desc";
type Report = { cycleId: string; items: Participation[]; error: string };

const reportColumns: { field: SortField; label: string }[] = [
  { field: "target_name", label: "Office" },
  { field: "eligible", label: "Eligible" },
  { field: "submitted", label: "Submitted" },
  { field: "percent", label: "Completion" },
];

export default function AdminParticipationPage() {
  const [catalog, setCatalog] = useState<{ items: Cycle[]; error: string } | null>(null);
  const [cycleId, setCycleId] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [sortField, setSortField] = useState<SortField>("percent");
  const [sortOrder, setSortOrder] = useState<SortOrder>("desc");

  useEffect(() => {
    let active = true;
    apiFetch<{ items: Cycle[] }>("/api/admin/cycles")
      .then(({ items }) => {
        if (!active) return;
        setCatalog({ items, error: "" });
        const selected = items.find((cycle) => cycle.status === "open") ?? items[0];
        if (selected) setCycleId(String(selected.id));
      })
      .catch((requestError: Error) => {
        if (active) setCatalog({ items: [], error: requestError.message });
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!cycleId) return;
    let active = true;
    apiFetch<{ items: Participation[] }>(`/api/admin/participation?cycle_id=${encodeURIComponent(cycleId)}`)
      .then(({ items }) => {
        const offices = items.filter((item) => item.submitted > 0);
        if (active) setReport({ cycleId, items: offices, error: "" });
      })
      .catch((requestError: Error) => {
        if (active) setReport({ cycleId, items: [], error: requestError.message });
      });
    return () => {
      active = false;
    };
  }, [cycleId]);

  const cycles = catalog?.items ?? [];
  const activeReport = report?.cycleId === cycleId ? report : null;
  const items = activeReport?.items ?? [];
  const error = catalog?.error || activeReport?.error || "";
  const loading = catalog === null || (cycleId !== "" && activeReport === null);
  const totals = items.reduce(
    (acc, item) => ({ eligible: acc.eligible + item.eligible, submitted: acc.submitted + item.submitted }),
    { eligible: 0, submitted: 0 },
  );
  const overallPercent = totals.eligible > 0 ? Math.round((totals.submitted / totals.eligible) * 100) : 0;
  const sortedItems = [...items].sort((first, second) => {
    const left = first[sortField];
    const right = second[sortField];
    const comparison = typeof left === "string"
      ? left.localeCompare(String(right))
      : left - Number(right);
    return sortOrder === "asc" ? comparison : -comparison;
  });

  function handleSort(field: SortField) {
    if (sortField === field) {
      setSortOrder((current) => current === "asc" ? "desc" : "asc");
    } else {
      setSortField(field);
      setSortOrder("desc");
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-7 xl:flex xl:h-[calc(100dvh-8.375rem)] xl:flex-col xl:gap-7 xl:space-y-0 xl:[&>header]:shrink-0 xl:[&>p]:shrink-0">
      <header className="relative isolate overflow-hidden rounded-3xl bg-linear-to-br from-capsu-banner-start via-capsu-banner-middle to-capsu-banner-end px-6 py-7 text-white shadow-lg shadow-slate-900/10 sm:px-9 sm:py-9">
        <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 -z-10 w-2/3 bg-[linear-gradient(to_right,#ffffff14_1px,transparent_1px),linear-gradient(to_bottom,#ffffff14_1px,transparent_1px)] bg-size-[28px_28px] mask-[linear-gradient(to_left,black,transparent_85%)]" />
        <div className="flex flex-wrap items-center justify-between gap-6">
          <div>
            <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">Participation</h1>
            <p className="mt-3 max-w-md text-sm leading-6 text-slate-100">
              Track evaluation completion by cycle and target. This report shows aggregate counts.
            </p>
          </div>
          <label className="block w-full min-w-0 rounded-2xl border border-white/25 bg-white/10 p-4 text-sm font-semibold text-teal-50 sm:max-w-xs">
            Evaluation cycle
            <select
              value={cycleId}
              disabled={cycles.length === 0}
              onChange={(event) => {
                setReport(null);
                setCycleId(event.target.value);
              }}
              className="mt-2 block w-full rounded-xl border border-white/30 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-900 outline-none focus-visible:ring-4 focus-visible:ring-teal-200/50 disabled:opacity-70"
            >
              <option value="">{catalog === null ? "Loading cycles…" : "Select a cycle"}</option>
              {cycles.map((cycle) => <option key={cycle.id} value={cycle.id}>{cycle.name} ({cycle.status})</option>)}
            </select>
          </label>
        </div>
      </header>

      {error && <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800">{error}</p>}

      {!loading && !error && cycleId && items.length > 0 && (
        <dl aria-label="Participation totals" className="grid gap-4 sm:grid-cols-3 xl:shrink-0">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <dt className="text-sm font-semibold text-slate-700">Evaluated offices</dt>
            <dd className="mt-3 text-4xl font-bold tracking-tight text-[#0C356A] tabular-nums">{items.length.toLocaleString()}</dd>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <dt className="text-sm font-semibold text-slate-700">Submissions</dt>
            <dd className="mt-3 text-4xl font-bold tracking-tight text-[#0C356A] tabular-nums">{totals.submitted.toLocaleString()}</dd>
            <dd className="mt-2 text-xs text-slate-600">of {totals.eligible.toLocaleString()} eligible submissions</dd>
          </div>
          <div className="rounded-2xl border border-teal-200 bg-teal-50 p-5 shadow-sm">
            <dt className="text-sm font-semibold text-teal-900">Overall completion</dt>
            <dd className="mt-3 text-4xl font-bold tracking-tight text-teal-950 tabular-nums">{overallPercent}%</dd>
            <dd aria-hidden="true" className="mt-3 h-2 overflow-hidden rounded-full bg-teal-200">
              <div className="h-full rounded-full bg-teal-700" style={{ width: `${Math.min(100, Math.max(0, overallPercent))}%` }} />
            </dd>
          </div>
        </dl>
      )}

      <section aria-labelledby="participation-report-title" className="flex min-h-0 flex-col overflow-hidden xl:flex-1 rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="shrink-0 border-b border-slate-200 px-5 py-4 sm:px-6">
          <h2 id="participation-report-title" className="text-xl font-bold tracking-tight text-[#0C356A]">Participation by office</h2>
        </div>
        {loading ? (
          <AdminLoadingSkeleton label="Loading participation data…" className="p-4" />
        ) : error || !cycleId || items.length === 0 ? (
          <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">
            {error ? "Participation data is unavailable."
              : cycles.length === 0 ? "No evaluation cycles have been created."
                : !cycleId ? "Select an evaluation cycle to view participation."
                  : "No offices have received an evaluation in this cycle."}
          </p>
        ) : (
          <div role="region" aria-labelledby="participation-report-title" tabIndex={0} className="max-h-[60dvh] min-h-0 overflow-auto overscroll-contain focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 xl:max-h-none xl:flex-1">
            <table aria-labelledby="participation-report-title" className="w-full min-w-[34rem] text-left text-sm">
              <thead className="sticky top-0 z-10 bg-slate-50 text-slate-700">
                <tr>
                  {reportColumns.map(({ field, label }) => (
                    <th
                      key={field}
                      scope="col"
                      aria-sort={sortField === field ? (sortOrder === "asc" ? "ascending" : "descending") : undefined}
                      className={field === "target_name" ? "px-5 py-2 sm:px-6" : "px-5 py-2 text-right sm:px-6"}
                    >
                      <button
                        type="button"
                        onClick={() => handleSort(field)}
                        className="inline-flex items-center gap-1.5 rounded-md py-2 text-xs font-semibold hover:text-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                      >
                        {label}
                        <span aria-hidden="true" className={sortField === field ? "text-teal-700" : "text-slate-400"}>
                          {sortField === field ? (sortOrder === "asc" ? "↑" : "↓") : "↕"}
                        </span>
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sortedItems.map((item) => (
                  <tr key={item.id} className="transition hover:bg-slate-50/70">
                    <th scope="row" className="px-5 py-4 font-semibold text-slate-900 sm:px-6">
                      <span className="block">{item.target_name}</span>
                      {item.evaluator_roles.length > 0 && (
                        <span className="mt-1 block text-xs font-normal text-slate-600">
                          Evaluator {item.evaluator_roles.length === 1 ? "role" : "roles"}: {item.evaluator_roles.map((role) => roleLabels[role] ?? role).join(", ")}
                        </span>
                      )}
                    </th>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-700 sm:px-6">{item.eligible.toLocaleString()}</td>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-700 sm:px-6">{item.submitted.toLocaleString()}</td>
                    <td className="px-5 py-4 sm:px-6">
                      <div className="flex items-center justify-end gap-3">
                        <span className="font-semibold tabular-nums text-teal-900">{item.percent}%</span>
                        <div aria-hidden="true" className="h-1.5 w-20 shrink-0 overflow-hidden rounded-full bg-slate-100">
                          <div className="h-full rounded-full bg-teal-600" style={{ width: `${Math.min(100, Math.max(0, item.percent))}%` }} />
                        </div>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
