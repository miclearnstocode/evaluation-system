"use client";

import AdminLoadingSkeleton from "./admin-loading-skeleton";
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import ReviewPageHeader from "./review-page-header";
import { TARGET_TYPE_LABELS, type TargetType } from "../lib/targets";

type Cycle = { id: number; name: string; status: string; target_ids: number[] };
type Target = {
  id: number;
  name: string;
  target_type: TargetType;
  campus_name: string | null;
  office_head_name?: string | null;
  is_central: boolean | number;
};
type EvaluatorData = {
  evaluator_number?: number;
  submitted: boolean;
  response_enabled?: boolean;
  total_score?: number | string | null;
  mean_score?: number | string | null;
};
const RATING_MAX = 5;
const PERFORMANCE_MODULES = [
  { id: "A", title: "Service Performance", weight: 40 },
  { id: "B", title: "Leadership Practices", weight: 30 },
  { id: "C", title: "Management and Accountability", weight: 30 },
] as const;
type ModuleId = (typeof PERFORMANCE_MODULES)[number]["id"] | "D";
type ModuleMeans = Partial<Record<ModuleId, number | null>>;
type ModuleCounts = Partial<Record<ModuleId, number>>;
type ModuleContributions = Partial<Record<Exclude<ModuleId, "D">, {
  percentage_points: number;
  max_points: number;
}>>;
type ReleaseDetails = {
  status?: string;
  valid_count?: number;
  excluded_count?: number;
};
type SubmissionData = ReleaseDetails & {
  items: EvaluatorData[];
  office_performance_percentage?: number | null;
  module_contributions?: ModuleContributions;
  module_means?: ModuleMeans;
  module_eligible_counts?: ModuleCounts;
};
type RosterEntry = { evaluator: EvaluatorData; id: number; name: string; marker: string };

function targetSubtitle(target: Target) {
  return target.office_head_name?.trim();
}

function getAvatarColor(name: string) {
  const colors = ["bg-blue-100 text-blue-600", "bg-teal-100 text-teal-600", "bg-indigo-100 text-indigo-600", "bg-purple-100 text-purple-600"];
  const charCode = name.charCodeAt(0) || 0;
  return colors[charCode % colors.length];
}

function scoreLabel(score: number | string | null | undefined) {
  if (score === null || score === undefined) return "—";
  const number = Number(score);
  return Number.isFinite(number) ? number.toFixed(2) : "—";
}

function ModuleMeanScores({
  means,
  eligibleCounts,
  officePercentage,
  contributions,
  availabilityMessage,
}: {
  means: ModuleMeans;
  eligibleCounts: ModuleCounts;
  officePercentage: number | null;
  contributions: ModuleContributions;
  availabilityMessage: string;
}) {
  const satisfactionMean = means.D ?? null;
  const satisfactionCount = eligibleCounts.D ?? 0;
  const satisfactionFill = Math.min(100, Math.max(0, (satisfactionMean ?? 0) / RATING_MAX * 100));

  return (
    <section aria-labelledby="module-mean-scores-title" className="border-b border-slate-200 px-5 py-5 sm:px-6">
      <div className="overflow-hidden rounded-2xl border border-slate-200">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-teal-100 bg-teal-50 px-4 py-4 sm:px-5">
          <div>
            <h3 id="module-mean-scores-title" className="font-semibold text-[#0C356A]">Mean scores by module</h3>
          </div>
          <div>
            <p className="text-xs font-semibold text-teal-800">Office performance (adjusted for scored modules)</p>
            <p className="text-2xl font-bold tabular-nums text-teal-950">{officePercentage === null ? "—" : `${scoreLabel(officePercentage)}%`}</p>
          </div>
        </header>
        <ul className="space-y-5 px-4 py-5 sm:px-5">
          {PERFORMANCE_MODULES.map(({ id, title, weight }) => {
            const mean = means[id] ?? null;
            const count = eligibleCounts[id];
            const contribution = contributions[id];
            const scoreRatio = contribution && contribution.max_points > 0
              ? contribution.percentage_points / contribution.max_points
              : (mean ?? 0) / RATING_MAX;
            const barWidth = mean === null ? 0 : Math.min(100, Math.max(0, scoreRatio * 100));
            return (
              <li key={id} className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="font-semibold text-slate-800">{id}. {title}</span>
                  <span className="shrink-0 font-semibold tabular-nums text-[#0C356A]">
                    {mean === null ? <><span aria-hidden="true">—</span><span className="sr-only">Score unavailable</span></> : scoreLabel(mean)}
                  </span>
                </div>
                <div aria-hidden="true" className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-teal-600" style={{ width: `${barWidth}%` }} />
                </div>
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-xs">
                  {count !== undefined && (
                    <p className="text-slate-600">
                      {count.toLocaleString()} eligible {count === 1 ? "evaluator" : "evaluators"}
                    </p>
                  )}
                  {mean !== null && (
                    <p className="font-semibold tabular-nums text-teal-800">
                      {scoreLabel(scoreRatio * weight)}% of {weight}%
                    </p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
        <div className="space-y-1 border-t border-slate-100 px-4 py-3 text-xs leading-5 text-slate-600 sm:px-5">
          <p>Each module shows its contribution at its base weight. The office performance percentage redistributes the weights of modules without qualifying ratings.</p>
          {availabilityMessage && <p role="status">{availabilityMessage}</p>}
        </div>
      </div>
      <section aria-labelledby="satisfaction-mean-title" className="mt-4 rounded-2xl border border-slate-200 p-5">
        <h3 id="satisfaction-mean-title" className="font-semibold text-[#0C356A]">D. Overall Satisfaction</h3>
        {satisfactionMean === null ? (
          <p className="mt-2 text-sm text-slate-600">No satisfaction ratings available.</p>
        ) : (
          <div className="mt-4 flex flex-wrap items-center gap-5">
            <svg aria-hidden="true" viewBox="0 0 112 112" className="size-[112px] shrink-0">
              <circle cx="56" cy="56" r="49" fill="none" stroke="#e2e8f0" strokeWidth="14" />
              {satisfactionFill > 0 && (
                <circle cx="56" cy="56" r="49" fill="none" stroke="#0047AB" strokeWidth="14"
                  strokeLinecap="round" pathLength="100"
                  strokeDasharray={satisfactionFill === 100 ? undefined : `${satisfactionFill} 100`}
                  transform="rotate(-90 56 56)" />
              )}
            </svg>
            <div>
              <p className="text-sm text-slate-600">Mean satisfaction score</p>
              <p className="text-2xl font-bold tabular-nums text-[#0C356A]">{scoreLabel(satisfactionMean)} / {RATING_MAX}</p>
              <p className="text-xs text-slate-600">
                {satisfactionCount.toLocaleString()} eligible {satisfactionCount === 1 ? "evaluator" : "evaluators"}
              </p>
            </div>
          </div>
        )}
      </section>
    </section>
  );
}

export function SubmissionsOverview() {
  const [cycles, setCycles] = useState<Cycle[]>([]);
  const [targets, setTargets] = useState<Target[]>([]);
  const [cycleId, setCycleId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [targetSearch, setTargetSearch] = useState("");
  
  const [evaluators, setEvaluators] = useState<EvaluatorData[]>([]);
  const [officePercentage, setOfficePercentage] = useState<number | null>(null);
  const [moduleContributions, setModuleContributions] = useState<ModuleContributions>({});
  const [moduleMeans, setModuleMeans] = useState<ModuleMeans>({});
  const [moduleCounts, setModuleCounts] = useState<ModuleCounts>({});
  const [releaseDetails, setReleaseDetails] = useState<ReleaseDetails>({});
  
  const [loadedSubmissionKey, setLoadedSubmissionKey] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    apiFetch<{ cycles: Cycle[]; targets: Target[] }>("/api/admin/results/options")
      .then(({ cycles: cycleItems, targets: targetItems }) => {
        if (!active) return;
        const availableCycles = cycleItems.filter(
          (cycle) => cycle.status === "open" || cycle.status === "closed",
        );
        setCycles(availableCycles);
        setTargets(targetItems);
        if (availableCycles.length) {
          setCycleId(String(availableCycles[0].id));
          const firstTarget = targetItems.find((target) =>
            availableCycles[0].target_ids.includes(target.id),
          );
          if (firstTarget) setTargetId(String(firstTarget.id));
        }
      })
      .catch((requestError: Error) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoadingOptions(false); });
    return () => { active = false; };
  }, []);

  const selectedCycle = cycles.find((cycle) => String(cycle.id) === cycleId);
  const availableTargets = targets.filter((target) => selectedCycle?.target_ids.includes(target.id));
  const normalizedTargetSearch = targetSearch.trim().toLowerCase();
  const filteredTargets = availableTargets.filter((target) =>
    [
      target.name,
      TARGET_TYPE_LABELS[target.target_type],
      targetSubtitle(target),
      target.campus_name,
    ].some((value) => value?.toLowerCase().includes(normalizedTargetSearch)),
  );
  const submissionRequestKey = `${cycleId}:${targetId}`;
  const loadingSubmissions = Boolean(cycleId && targetId) && loadedSubmissionKey !== submissionRequestKey;

  useEffect(() => {
    if (!cycleId || !targetId) return;
    let active = true;
    apiFetch<SubmissionData>(
      `/api/admin/super-admin/submissions?cycle_id=${encodeURIComponent(cycleId)}&target_id=${encodeURIComponent(targetId)}`,
    )
      .then((data) => {
        if (active) {
          setEvaluators([...data.items].sort((a, b) => Number(b.submitted) - Number(a.submitted)));
          setOfficePercentage(data.office_performance_percentage ?? null);
          setModuleContributions(data.module_contributions ?? {});
          setModuleMeans(data.module_means ?? {});
          setModuleCounts(data.module_eligible_counts ?? {});
          setReleaseDetails({
            status: data.status,
            valid_count: data.valid_count,
            excluded_count: data.excluded_count,
          });
        }
      })
      .catch((requestError: Error) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoadedSubmissionKey(submissionRequestKey); });
    return () => { active = false; };
  }, [cycleId, submissionRequestKey, targetId]);

  function resetSelection() {
    setError("");
    setEvaluators([]);
    setOfficePercentage(null);
    setModuleContributions({});
    setModuleMeans({});
    setModuleCounts({});
    setReleaseDetails({});
    setLoadedSubmissionKey("");
  }

  const currentTarget = availableTargets.find((target) => String(target.id) === targetId);
  const currentTargetSubtitle = currentTarget && targetSubtitle(currentTarget);
  const roster: RosterEntry[] = evaluators.map((evaluator, index) => {
    const number = evaluator.evaluator_number ?? index + 1;
    const name = `Response ${number}`;
    return {
      evaluator,
      id: number,
      name,
      marker: String(number),
    };
  });
  const visibleRoster = roster.filter(({ evaluator }) => evaluator.submitted && evaluator.response_enabled);
  const validCount = releaseDetails.valid_count ?? visibleRoster.length;
  const excludedCount = releaseDetails.excluded_count ?? 0;
  const submittedCount = validCount + excludedCount;
  const hasModuleScores = Object.values(moduleMeans).some(score => score != null);
  const moduleAvailability = hasModuleScores
    ? ""
    : releaseDetails.status === "no_valid_responses" && submittedCount > 0
      ? "No submitted responses meet the module completion rule yet."
      : "No scored module responses are available.";

  return (
    <div className="mx-auto max-w-7xl space-y-7">
      <ReviewPageHeader
        title="Submission Review"
        description="Review submission status and mean scores by module for each office."
      >
        <label className="block w-full min-w-0 rounded-2xl border border-white/25 bg-white/10 p-4 text-sm font-semibold text-teal-50 sm:max-w-xs">
          Evaluation cycle
          <select
            value={cycleId}
            disabled={loadingOptions || cycles.length === 0}
            onChange={(event) => {
              const nextCycleId = event.target.value;
              const nextCycle = cycles.find((cycle) => String(cycle.id) === nextCycleId);
              const nextTarget = targets.find((target) => nextCycle?.target_ids.includes(target.id));
              resetSelection();
              setTargetSearch("");
              setCycleId(nextCycleId);
              setTargetId(nextTarget ? String(nextTarget.id) : "");
            }}
            className="mt-2 block w-full rounded-xl bg-white px-3.5 py-2.5 text-sm font-medium text-slate-900 outline-none focus-visible:ring-4 focus-visible:ring-teal-200/50 disabled:opacity-70"
          >
            <option value="">{loadingOptions ? "Loading cycles…" : "Select a cycle"}</option>
            {cycles.map((cycle) => (
              <option key={cycle.id} value={cycle.id}>{cycle.name} ({cycle.status})</option>
            ))}
          </select>
        </label>
      </ReviewPageHeader>

      {error && (
        <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800">{error}</p>
      )}

      <div className="grid items-stretch gap-6 xl:grid-cols-[minmax(15rem,18rem)_minmax(0,1fr)]">
        <aside aria-labelledby="review-targets-title" className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 bg-slate-50 px-5 py-4">
            <h2 id="review-targets-title" className="font-semibold text-[#0C356A]">Evaluation targets</h2>
            {selectedCycle && (
              <p className="mt-1 text-xs text-slate-600">{availableTargets.length} in this cycle</p>
            )}
          </div>
          {availableTargets.length > 0 && (
            <div className="space-y-2 border-b border-slate-200 p-3">
              <label htmlFor="review-target-search" className="sr-only">Search evaluation targets</label>
              <input
                id="review-target-search"
                type="search"
                value={targetSearch}
                onChange={(event) => setTargetSearch(event.target.value)}
                placeholder="Search targets..."
                className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
              />
              {normalizedTargetSearch && (
                <p role="status" className="text-xs text-slate-600">
                  Showing {filteredTargets.length} of {availableTargets.length} targets
                </p>
              )}
            </div>
          )}
          {availableTargets.length === 0 ? (
            <p className="px-5 py-5 text-sm text-slate-600">
              {loadingOptions ? "Loading targets…" : selectedCycle ? "This cycle has no evaluation targets." : "No cycle selected."}
            </p>
          ) : filteredTargets.length === 0 ? (
            <p className="px-5 py-5 text-sm text-slate-600">No targets match “{targetSearch.trim()}”.</p>
          ) : (
            <ul id="review-target-list" className="min-h-0 max-h-[calc(100vh_-_9rem)] flex-1 space-y-1 overflow-y-auto p-2">
              {filteredTargets.map((target) => {
                const isSelected = String(target.id) === targetId;
                return (
                  <li key={target.id}>
                    <button
                      type="button"
                      aria-pressed={isSelected}
                      onClick={() => {
                        if (isSelected) return;
                        resetSelection();
                        setTargetId(String(target.id));
                      }}
                      className={`block w-full rounded-xl border px-3.5 py-3 text-left transition focus-visible:outline-2 focus-visible:outline-teal-700 disabled:cursor-wait ${
                        isSelected ? "border-teal-200 bg-teal-50 text-teal-950" : "border-transparent text-slate-800 hover:bg-slate-50"
                      }`}
                    >
                      <span className="block text-sm font-semibold">{target.name}</span>
                      <span className="mt-1 block text-xs text-slate-600">
                        {[TARGET_TYPE_LABELS[target.target_type], targetSubtitle(target)].filter(Boolean).join(" \u00b7 ")}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </aside>

        <section aria-labelledby="review-office-title" className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-5 py-5 sm:px-6">
            <h2 id="review-office-title" className="text-xl font-bold tracking-tight text-[#0C356A]">
              {currentTarget?.name ?? "Office review"}
            </h2>
            {currentTargetSubtitle && (
              <p className="mt-1 text-sm text-slate-600">
                {currentTargetSubtitle}
              </p>
            )}
          </div>

          {loadingOptions || loadingSubmissions ? (
            <AdminLoadingSkeleton label="Loading submissions…" className="p-4" />
          ) : !currentTarget ? (
            <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">
              {cycles.length === 0 ? "No open or closed cycles are available for review." : "Select an evaluation target to view submissions."}
            </p>
          ) : error && evaluators.length === 0 ? (
            <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">Submission data is unavailable.</p>
          ) : (
            <div>
              <dl aria-label="Office submission summary" className="grid grid-cols-2 gap-3 border-b border-slate-100 bg-slate-50 px-5 py-4 sm:grid-cols-3 sm:px-6">
                <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                  <dt className="text-xs font-semibold text-slate-600">Submitted</dt>
                  <dd className="mt-1 text-2xl font-bold text-[#0C356A] tabular-nums">{submittedCount}</dd>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                  <dt className="text-xs font-semibold text-slate-600">Valid</dt>
                  <dd className="mt-1 text-2xl font-bold text-[#0C356A] tabular-nums">{validCount}</dd>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                  <dt className="text-xs font-semibold text-slate-600">Excluded</dt>
                  <dd className="mt-1 text-2xl font-bold text-[#0C356A] tabular-nums">{excludedCount}</dd>
                </div>
              </dl>

              <ModuleMeanScores
                means={moduleMeans}
                eligibleCounts={moduleCounts}
                officePercentage={officePercentage}
                contributions={moduleContributions}
                availabilityMessage={moduleAvailability}
              />

              {visibleRoster.length === 0 ? (
                validCount > 0 ? (
                  <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">
                    No individual scores are available for this target.
                  </p>
                ) : null
              ) : (
                <ul aria-label="Evaluators" className="divide-y divide-slate-100">
                  {visibleRoster.map(({ evaluator, id, name, marker }) => {
                    const submitted = evaluator.submitted;
                    return (
                      <li key={id} id={`review-evaluator-${id}`} tabIndex={-1} className="flex scroll-mt-24 flex-wrap items-center justify-between gap-3 px-5 py-4 transition hover:bg-slate-50/70 target:bg-teal-50 sm:px-6">
                        <div className="flex min-w-0 items-center gap-3">
                          <span aria-hidden="true" className={`grid h-10 w-10 shrink-0 place-items-center rounded-full text-sm font-bold uppercase ${getAvatarColor(name)}`}>
                            {marker}
                          </span>
                          <p className="min-w-0 text-sm font-semibold wrap-anywhere text-slate-900">{name}</p>
                        </div>

                        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                          <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${
                            submitted ? "bg-teal-50 text-teal-800 ring-teal-200" : "bg-amber-50 text-amber-800 ring-amber-200"
                          }`}>
                            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-current" />
                            {submitted ? "Submitted" : "Pending"}
                          </span>
                          {submitted && (
                            <span className="text-xs tabular-nums text-slate-700">Mean {scoreLabel(evaluator.mean_score)}</span>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
