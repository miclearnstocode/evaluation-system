"use client";

import AdminLoadingSkeleton from "./admin-loading-skeleton";
import { useEffect, useMemo, useRef, useState } from "react";
import { EVALUATION_MODULES } from "../evaluation/evaluation-modules";
import { apiFetch, refreshWhileVisible } from "../lib/api";
import { getTargetLocationLabel, TARGET_TYPE_LABELS, type TargetType } from "../lib/targets";
import ReviewPageHeader from "./review-page-header";

type Cycle = { id: number; name: string; status: "open" | "closed" };
const scoredModules = EVALUATION_MODULES.filter(module => module.id !== "other");
type ModuleId = (typeof scoredModules)[number]["id"];
type EvaluatorMean = { evaluator_number: number; mean_score: number };
type OfficeStanding = {
  target_id: number;
  target_name: string;
  target_type: TargetType;
  campus_name: string | null;
  is_central: boolean | number;
  office_mean_score: number | null;
  response_count?: number;
  module_means?: Partial<Record<ModuleId, number | null>>;
  evaluator_means?: EvaluatorMean[];
};
type StandingResponse = {
  role: "admin" | "super_admin";
  cycles: Cycle[];
  selected_cycle_id: number | null;
  items: OfficeStanding[];
};

function isStandingResponse(value: unknown): value is StandingResponse {
  return (
    typeof value === "object" && value !== null &&
    "role" in value && (value.role === "admin" || value.role === "super_admin") &&
    "cycles" in value && Array.isArray(value.cycles) &&
    "items" in value && Array.isArray(value.items)
  );
}

function scoreLabel(score: number | null | undefined) {
  return score === null || score === undefined ? "—" : score.toFixed(2);
}

export default function OfficeStandingPage({
  expectedRole,
}: {
  expectedRole: "admin" | "super_admin";
}) {
  const [role, setRole] = useState<StandingResponse["role"] | null>(null);
  const [cycles, setCycles] = useState<Cycle[]>([]);
  const [cycleId, setCycleId] = useState("");
  const [items, setItems] = useState<OfficeStanding[]>([]);
  const [selectedTargetId, setSelectedTargetId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const initialCycleHandled = useRef(false);
  const detailsDialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    let active = true;
    apiFetch<unknown>("/api/admin/standing")
      .then((data) => {
        if (!active) return;
        if (!isStandingResponse(data)) {
          throw new Error("The office standing response was incomplete. Refresh and try again.");
        }
        if (data.role !== expectedRole) {
          setError("This page is not available for your account role.");
          return;
        }
        setRole(data.role);
        setCycles(data.cycles);
        setItems(data.items);
        setCycleId(data.selected_cycle_id ? String(data.selected_cycle_id) : "");
      })
      .catch((requestError: Error) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [expectedRole]);

  const selectedCycle = cycles.find((cycle) => String(cycle.id) === cycleId);
  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return items;
    return items.filter((item) => [
      item.target_name,
      TARGET_TYPE_LABELS[item.target_type],
      item.campus_name,
      getTargetLocationLabel(item.campus_name, Boolean(item.is_central)),
    ].some((value) => value?.toLowerCase().includes(query)));
  }, [items, searchQuery]);

  useEffect(() => {
    if (!cycleId) return;
    const isInitialCycle = !initialCycleHandled.current;
    initialCycleHandled.current = true;

    let active = true;
    const controller = new AbortController();
    let requestPending = false;
    const loadStanding = async () => {
      if (requestPending) return;
      requestPending = true;
      try {
        const data = await apiFetch<unknown>(
          `/api/admin/standing?cycle_id=${encodeURIComponent(cycleId)}`,
          { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25000)]) },
        );
        if (!active) return;
        if (!isStandingResponse(data)) {
          throw new Error("The office standing response was incomplete. Refresh and try again.");
        }
        if (data.role !== expectedRole) {
          setRole(null);
          setItems([]);
          setSelectedTargetId(null);
          setError("This page is not available for your account role.");
          return;
        }
        setItems(data.items);
        setSelectedTargetId((current) =>
          data.items.some((item) => item.target_id === current)
            ? current
            : null,
        );
      } catch (requestError) {
        if (active) {
          setError(requestError instanceof Error ? requestError.message : "Could not load office scores.");
        }
      } finally {
        requestPending = false;
        if (active) setLoading(false);
      }
    };
    if (!isInitialCycle) void loadStanding();
    const stopRefreshing = selectedCycle?.status === "open"
      ? refreshWhileVisible(loadStanding, 60000)
      : undefined;
    return () => {
      active = false;
      controller.abort();
      stopRefreshing?.();
    };
  }, [cycleId, expectedRole, selectedCycle?.status]);

  const selectedTarget = items.find((item) => item.target_id === selectedTargetId);

  useEffect(() => {
    const dialog = detailsDialog.current;
    if (!dialog) return;
    if (role === "super_admin" && selectedTarget) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [role, selectedTarget]);

  return (
    <div className="mx-auto max-w-7xl space-y-7">
      <ReviewPageHeader
        title="Live Office Standing"
        description="Office means average the scores of submitted evaluations across survey sections."
      >
        <label id="standing-cycle-filter" className="block w-full min-w-0 rounded-2xl border border-white/25 bg-white/10 p-4 text-sm font-semibold text-teal-50 sm:max-w-xs">
          Evaluation cycle
          <select
            value={cycleId}
            onChange={(event) => {
              setCycleId(event.target.value);
              setItems([]);
              setSelectedTargetId(null);
              setSearchQuery("");
              setLoading(Boolean(event.target.value));
              setError("");
            }}
            disabled={!cycles.length}
            className="mt-2 block w-full rounded-xl bg-white px-3.5 py-2.5 text-sm font-medium text-slate-900 outline-none focus-visible:ring-4 focus-visible:ring-teal-200/50 disabled:opacity-70"
          >
            <option value="">Select a cycle</option>
            {cycles.map((cycle) => (
              <option key={cycle.id} value={cycle.id}>
                {cycle.name} ({cycle.status})
              </option>
            ))}
          </select>
        </label>
      </ReviewPageHeader>

      {error && (
        <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800">
          {error}
        </p>
      )}
      {loading && <AdminLoadingSkeleton label="Loading office scores…" className="p-4" />}
      {!loading && !error && !cycles.length && (
        <p className="rounded-xl border border-slate-200 bg-white px-5 py-6 text-sm text-slate-600">
          No open or completed evaluation cycles are available.
        </p>
      )}
      {!loading && !error && cycleId && items.length === 0 && (
        <p className="rounded-xl border border-slate-200 bg-white px-5 py-6 text-sm text-slate-600">
          This cycle has no active evaluation targets.
        </p>
      )}

      {!!items.length && (
        <section aria-labelledby="office-scores-title" className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <h2 id="office-scores-title" className="text-xl font-bold tracking-tight text-[#0C356A]">Office scores</h2>
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="office-standing-search" className="sr-only">Search offices</label>
              <input
                id="office-standing-search"
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search by office, type, or campus"
                className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 sm:w-64"
              />
              {selectedCycle?.status === "open" && (
                <p className="rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800">
                  Refreshes every 30 seconds while this page is visible
                </p>
              )}
            </div>
          </div>
          <ul aria-label="Office scores" className="max-h-128 space-y-3 overflow-y-auto p-3 lg:hidden">
            {filteredItems.length === 0 ? (
              <li role="status" className="rounded-xl border border-slate-200 px-4 py-6 text-center text-sm text-slate-600">
                No offices match “{searchQuery.trim()}”.
              </li>
            ) : filteredItems.map((item) => (
              <li
                key={item.target_id}
                className={`rounded-xl border p-4 ${
                  role === "super_admin" && selectedTargetId === item.target_id
                    ? "border-teal-200 bg-teal-50/50"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="wrap-break-word font-semibold text-slate-800">{item.target_name}</h3>
                    <p className="mt-1 text-xs text-slate-500">
                      {TARGET_TYPE_LABELS[item.target_type]} · {getTargetLocationLabel(item.campus_name, Boolean(item.is_central))}
                    </p>
                  </div>
                  {role === "super_admin" && (
                    <button
                      type="button"
                      aria-haspopup="dialog"
                      aria-label={`View details for ${item.target_name}`}
                      aria-controls="office-score-details"
                      onClick={() => setSelectedTargetId(item.target_id)}
                      className="shrink-0 rounded-lg border border-teal-200 bg-white px-3 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                    >
                      Details
                    </button>
                  )}
                </div>
                <dl className={`mt-4 grid gap-3 ${role === "super_admin" ? "grid-cols-2" : "grid-cols-1"}`}>
                  {role === "super_admin" && (
                    <div className="rounded-lg bg-slate-50 p-3">
                      <dt className="text-xs font-medium text-slate-600">Responses</dt>
                      <dd className="mt-1 font-semibold text-slate-800">{item.response_count ?? 0}</dd>
                    </div>
                  )}
                  <div className="rounded-lg bg-teal-50 p-3">
                    <dt className="text-xs font-medium text-teal-800">Office mean score</dt>
                    <dd className="mt-1 font-semibold text-teal-900">{scoreLabel(item.office_mean_score)}</dd>
                  </div>
                </dl>
              </li>
            ))}
          </ul>
          <div className="hidden max-h-128 overflow-auto lg:block">
            <table className="w-full min-w-152 text-left text-sm">
              <thead>
                <tr className="sticky top-0 bg-slate-50 text-[#0C356A]">
                  <th scope="col" className="px-5 py-3.5 font-semibold">Office</th>
                  {role === "super_admin" && (
                    <th scope="col" className="px-5 py-3.5 text-right font-semibold">Responses</th>
                  )}
                  <th scope="col" className="px-5 py-3.5 text-right font-semibold">Office mean score</th>
                  {role === "super_admin" && <th scope="col" className="px-5 py-3.5 text-right font-semibold">Details</th>}
                </tr>
              </thead>
              <tbody>
                {filteredItems.length === 0 ? (
                  <tr>
                    <td colSpan={role === "super_admin" ? 4 : 2} className="px-5 py-6 text-center text-sm text-slate-600">
                      No offices match “{searchQuery.trim()}”.
                    </td>
                  </tr>
                ) : filteredItems.map((item) => (
                  <tr
                    key={item.target_id}
                    className={`border-t border-slate-100 ${
                      role === "super_admin" && selectedTargetId === item.target_id ? "bg-teal-50/50" : ""
                    }`}
                  >
                    <td className="px-5 py-4">
                      <p className="font-medium text-slate-800">{item.target_name}</p>
                      <p className="mt-1 text-xs text-slate-500">
                        {TARGET_TYPE_LABELS[item.target_type]} · {getTargetLocationLabel(item.campus_name, Boolean(item.is_central))}
                      </p>
                    </td>
                    {role === "super_admin" && (
                      <td className="px-5 py-4 text-right text-slate-600">{item.response_count ?? 0}</td>
                    )}
                    <td className="px-5 py-4 text-right font-semibold text-teal-800">
                      {scoreLabel(item.office_mean_score)}
                    </td>
                    {role === "super_admin" && (
                      <td className="px-5 py-4 text-right">
                        <button
                          type="button"
                          aria-haspopup="dialog"
                          aria-label={`View details for ${item.target_name}`}
                          aria-controls="office-score-details"
                          onClick={() => setSelectedTargetId(item.target_id)}
                          className="rounded-lg border border-teal-200 bg-white px-3 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                        >
                          View details
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <dialog
        ref={detailsDialog}
        id="office-score-details"
        aria-labelledby="office-score-details-title"
        onClose={() => setSelectedTargetId(null)}
        className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-5xl overflow-y-auto overscroll-contain rounded-2xl border border-slate-200 bg-slate-50 p-4 shadow-2xl backdrop:bg-slate-950/50 backdrop:backdrop-blur-sm sm:p-6"
      >
        {role === "super_admin" && selectedTarget && (
          <>
            <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
              <h2 id="office-score-details-title" className="min-w-0 wrap-anywhere text-xl font-bold text-[#0C356A]">{selectedTarget.target_name}</h2>
              <button type="button" onClick={() => detailsDialog.current?.close()}
                className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-teal-50">
                Close
              </button>
            </header>
            <div className="grid gap-5 lg:grid-cols-2">
              <div className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <div className="border-b border-slate-200 px-5 py-4">
                  <h3 className="font-semibold text-[#0C356A]">Mean score by module</h3>
                </div>
                <div className="divide-y divide-slate-100">
                  {scoredModules.map((module) => (
                    <div key={module.id} className="flex items-center justify-between gap-4 px-5 py-4">
                      <span className="text-sm text-slate-700">{module.id}. {module.title}</span>
                      <span className="font-semibold text-teal-800">{scoreLabel(selectedTarget.module_means?.[module.id])}</span>
                    </div>
                  ))}
                  {!scoredModules.some(module => selectedTarget.module_means?.[module.id] != null) && (
                    <p className="px-5 py-4 text-sm text-slate-500">No module scores are available.</p>
                  )}
                </div>
              </div>

              <div className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                <div className="border-b border-slate-200 px-5 py-4">
                  <h3 className="font-semibold text-[#0C356A]">Evaluator mean scores</h3>
                </div>
                <div className="max-h-80 overflow-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="sticky top-0 bg-slate-50 text-[#0C356A]">
                        <th scope="col" className="px-5 py-3 font-semibold">Evaluator</th>
                        <th scope="col" className="px-5 py-3 text-right font-semibold">Mean score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedTarget.evaluator_means?.map((evaluator, index) => (
                        <tr key={evaluator.evaluator_number ?? index + 1} className="border-t border-slate-100">
                          <td className="px-5 py-3 text-slate-700">Evaluator {evaluator.evaluator_number ?? index + 1}</td>
                          <td className="px-5 py-3 text-right font-semibold text-teal-800">
                            {scoreLabel(evaluator.mean_score)}
                          </td>
                        </tr>
                      ))}
                      {!selectedTarget.evaluator_means?.length && (
                        <tr><td colSpan={2} className="px-5 py-5 text-slate-500">No evaluator scores yet.</td></tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </>
        )}
      </dialog>
    </div>
  );
}
