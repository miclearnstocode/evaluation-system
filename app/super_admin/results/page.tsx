"use client";

import AdminLoadingSkeleton from "../../components/admin-loading-skeleton";
import { useEffect, useMemo, useState } from "react";
import { apiFetch, refreshWhileVisible } from "../../lib/api";
import { getTargetLocationLabel, TARGET_TYPE_LABELS, type TargetType } from "../../lib/targets";
import CycleReport from "./cycle-report";
import ReviewPageHeader from "../../components/review-page-header";
import SearchableSelect from "../../components/searchable-select";

type Cycle = { id: number; name: string; status: string; target_ids: number[] };
type Target = { id: number; name: string; target_type: TargetType; campus_name: string | null; is_central: boolean | number };
type Distribution = { value: number; label: string; count: number };
const resultModules = [
  { id: "A", title: "Module A · Service Performance" },
  { id: "B", title: "Module B · Leadership Practices" },
  { id: "C", title: "Module C · Management and Accountability" },
  { id: "D", title: "Module D · Overall Satisfaction" },
  { id: null, title: "Other questions" },
] as const;

type ResultQuestion = {
  module?: (typeof resultModules)[number]["id"];
  id: number;
  text: string;
  type: string;
  mean: number | string | null;
  distribution: Distribution[];
};
type IndividualAnswer = {
  question: string;
  answer: number | string | string[];
  score: number | null;
};
type IndividualResponse = {
  answers: IndividualAnswer[];
  total_score?: number | null;
  mean_score?: number | null;
  section_scores?: { section_id: number; title: string; score: number }[];
};
type IndividualResponseCache = { key: string; items: IndividualResponse[] };
type Results = {
  released: boolean;
  status: string;
  response_count: number;
  cycle?: { id: number; name: string };
  target?: { id: number; name: string };
  questions?: ResultQuestion[];
  individual_response_count: number;
};

const filterClassName = "mt-1.5 block w-full min-w-0 rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10 disabled:bg-slate-100";

export default function SuperAdminResultsPage() {
  const [cycles, setCycles] = useState<Cycle[]>([]);
  const [targets, setTargets] = useState<Target[]>([]);
  const [view, setView] = useState<"summary" | "office">("summary");
  const [cycleId, setCycleId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [modulePage, setModulePage] = useState(0);
  const [results, setResults] = useState<Results | null>(null);
  const [individualResponses, setIndividualResponses] = useState<IndividualResponseCache | null>(null);
  const [failedIndividualResponseKey, setFailedIndividualResponseKey] = useState<string | null>(null);
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [loadingResults, setLoadingResults] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiFetch<{ cycles: Cycle[]; targets: Target[] }>("/api/admin/results/options?submitted_only=1")
      .then((data) => {
        if (!active) return;
        const availableCycles = data.cycles;
        setCycles(availableCycles);
        setTargets(data.targets);
        if (availableCycles.length) {
          const firstCycleId = String(availableCycles[0].id);
          setCycleId(firstCycleId);
          const firstTarget = data.targets.find((target) => availableCycles[0].target_ids.includes(target.id));
          setTargetId(firstTarget ? String(firstTarget.id) : "");
          setLoadingResults(Boolean(firstTarget));
        }
      })
      .catch((requestError: Error) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoadingOptions(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const populatedModules = resultModules.filter(({ id }) =>
    results?.questions?.some((question) => (question.module ?? null) === id),
  );
  const hasIndividualResponses = Boolean(results?.individual_response_count);
  const pageCount = populatedModules.length + Number(hasIndividualResponses);
  const currentPage = Math.min(modulePage, Math.max(0, pageCount - 1));
  const currentModule = populatedModules[currentPage];
  const individualResponseKey = `${cycleId}:${targetId}:${results?.individual_response_count ?? 0}`;
  const selectedIndividualResponses = individualResponses?.key === individualResponseKey
    ? individualResponses.items
    : null;
  const shouldLoadIndividualResponses = view === "office" && Boolean(results?.released)
    && hasIndividualResponses && currentPage === populatedModules.length;
  const loadingIndividualResponses = shouldLoadIndividualResponses
    && selectedIndividualResponses === null
    && failedIndividualResponseKey !== individualResponseKey;
  const selectedCycle = cycles.find((cycle) => String(cycle.id) === cycleId);
  const availableTargets = useMemo(
    () => targets.filter((target) => selectedCycle?.target_ids.includes(target.id)),
    [targets, selectedCycle],
  );
  const targetOptions = useMemo(
    () => availableTargets.map((target) => {
      const type = TARGET_TYPE_LABELS[target.target_type];
      const location = getTargetLocationLabel(target.campus_name, Boolean(target.is_central));
      return {
        value: String(target.id),
        label: target.name,
        selectedLabel: `${type}: ${target.name} — ${location}`,
        description: `${type} · ${location}`,
        searchText: `${type} ${target.name} ${target.campus_name ?? ""} ${location}`,
      };
    }),
    [availableTargets],
  );

  useEffect(() => {
    if (view !== "office" || !cycleId || !targetId) return;
    let active = true;
    const controller = new AbortController();
    let requestPending = false;
    const loadResults = async (initialLoad = false) => {
      if (requestPending) return;
      requestPending = true;
      try {
        const data = await apiFetch<Results>(
          `/api/admin/results?cycle_id=${encodeURIComponent(cycleId)}&target_id=${encodeURIComponent(targetId)}`,
          { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25000)]) },
        );
        if (active) {
          setResults(data);
          setError("");
        }
      } catch (requestError) {
        if (active) {
          setError(requestError instanceof Error ? requestError.message : "Could not load results.");
        }
      } finally {
        requestPending = false;
        if (active && initialLoad) setLoadingResults(false);
      }
    };
    void loadResults(true);
    const stopRefreshing = selectedCycle?.status === "open"
      ? refreshWhileVisible(() => loadResults(), 60000)
      : undefined;
    return () => {
      active = false;
      controller.abort();
      stopRefreshing?.();
    };
  }, [cycleId, targetId, selectedCycle?.status, view]);

  useEffect(() => {
    if (
      view !== "office" || !results?.released || !hasIndividualResponses
      || currentPage !== populatedModules.length
      || individualResponses?.key === individualResponseKey
    ) {
      return;
    }

    const controller = new AbortController();
    apiFetch<{ items: IndividualResponse[] }>(
      `/api/admin/results/individual-responses?cycle_id=${encodeURIComponent(cycleId)}&target_id=${encodeURIComponent(targetId)}`,
      { signal: controller.signal },
    )
      .then(({ items }) => setIndividualResponses({ key: individualResponseKey, items }))
      .catch((requestError: Error) => {
        if (!controller.signal.aborted) {
          setFailedIndividualResponseKey(individualResponseKey);
          setError(requestError.message);
        }
      });

    return () => controller.abort();
  }, [
    cycleId, targetId, currentPage, hasIndividualResponses, individualResponseKey,
    individualResponses, populatedModules.length, results?.released, view,
  ]);

  return (
    <div className="mx-auto max-w-7xl space-y-7">
      <ReviewPageHeader title="Results" description="Review results across the cycle or explore the scores for one office." />

      {cycles.length > 0 && (
        <div role="group" aria-label="Results view" className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-slate-100 p-1">
          {(["summary", "office"] as const).map(option => (
            <button
              key={option}
              type="button"
              aria-pressed={view === option}
              className={`rounded-lg px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-teal-600 ${view === option ? "bg-white text-teal-900 shadow-sm" : "text-slate-700 hover:bg-white/60"}`}
              onClick={() => {
                if (view === option) return;
                setView(option);
                setError("");
                setLoadingResults(option === "office" && Boolean(targetId) && !results);
              }}
            >
              {option === "summary" ? "Cycle summary" : "Office details"}
            </button>
          ))}
        </div>
      )}

      <section aria-label="Result filters" className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-2 sm:p-6">
        <label className="min-w-0 text-sm font-semibold text-slate-700">
          Evaluation cycle
          <select
            value={cycleId}
            onChange={(event) => {
              const nextCycleId = event.target.value;
              const nextCycle = cycles.find((cycle) => String(cycle.id) === nextCycleId);
              const nextTargets = targets.filter((target) => nextCycle?.target_ids.includes(target.id));
              setCycleId(nextCycleId);
              setTargetId(nextTargets.length ? String(nextTargets[0].id) : "");
              setResults(null);
              setModulePage(0);
              setLoadingResults(Boolean(nextTargets.length));
              setError("");
            }}
            disabled={loadingOptions}
            className={filterClassName}
          >
            <option value="">Select a cycle</option>
            {cycles.map((cycle) => <option key={cycle.id} value={cycle.id}>{cycle.name}</option>)}
          </select>
        </label>
        {view === "office" && (
          <SearchableSelect
            key={cycleId}
            id="results-target-search"
            label="Office or evaluation target"
            value={targetId}
            options={targetOptions}
            onChange={(nextTargetId) => {
              setTargetId(nextTargetId);
              setResults(null);
              setModulePage(0);
              setLoadingResults(Boolean(nextTargetId));
              setError("");
            }}
            disabled={!availableTargets.length}
            placeholder={availableTargets.length ? "Search by office, type, or campus" : "No evaluated targets in this cycle"}
            emptyMessage="No targets match that keyword."
          />
        )}
      </section>

      {cycleId && (
        <div hidden={view !== "summary"}>
          <CycleReport key={cycleId} cycleId={cycleId} />
        </div>
      )}
      {error && <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800">{error}</p>}
      {(loadingOptions || (view === "office" && loadingResults)) && <AdminLoadingSkeleton label="Loading results…" className="p-4" />}
      {!loadingOptions && !cycles.length && !error && (
        <p className="rounded-lg border border-slate-200 bg-white px-5 py-6 text-sm text-slate-600">
          Results become available when an evaluation cycle is open.
        </p>
      )}
      <div hidden={view !== "office"} className="space-y-5">
        {cycleId && !targetId && (
          <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
            {availableTargets.length ? "Select an office to see its results." : "No offices are available for this cycle."}
          </p>
        )}
        {!loadingResults && results && !results.released && (
          <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-5">
            <h2 className="font-semibold text-amber-950">No scored results yet</h2>
            <p className="mt-1 text-sm text-amber-900">
              {results.status === "no_scored_questions"
                ? "This survey has no scored questions."
                : "Results appear when a submitted response meets the module completion rule."}
            </p>
          </div>
        )}

        {results?.released && (
          <section className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-teal-200 bg-white p-5 shadow-sm sm:p-6">
              <div>
                <p className="text-sm font-medium text-slate-600">
                  {results.cycle?.name}{selectedCycle ? ` · ${selectedCycle.status}` : ""}
                </p>
                <h2 className="mt-1 text-2xl font-bold tracking-tight text-[#0C356A]">{results.target?.name}</h2>
                {selectedCycle?.status === "open" && (
                  <p className="mt-2 text-xs font-semibold text-teal-800">Live updates while the cycle is open</p>
                )}
              </div>
              <dl className="rounded-xl bg-teal-50 px-5 py-3">
                <dt className="text-xs font-semibold text-teal-800">Total responses</dt>
                <dd className="mt-1 text-3xl font-bold text-teal-950 tabular-nums">{results.response_count}</dd>
              </dl>
            </div>
            <div key={`${cycleId}:${targetId}:${currentPage}`} role="region" aria-label="Module results and submitted evaluations"
              tabIndex={0}
              className="max-h-[clamp(12rem,calc(100dvh-32rem),40rem)] space-y-5 overflow-y-auto overscroll-y-contain rounded-2xl border border-slate-200 bg-white p-4 shadow-sm focus-visible:outline-2 focus-visible:outline-teal-700 sm:p-5">
              {(currentModule ? [currentModule] : []).map(({ id, title }) => {
                const questions = results.questions?.filter((question) => (question.module ?? null) === id) ?? [];
                if (!questions.length) return null;

                return (
                  <section key={title} className="space-y-3">
                    <h3 className="text-lg font-semibold text-[#0C356A]">{title}</h3>
                    <ul className="space-y-3">
                      {questions.map((question) => {
                          const max = Math.max(1, ...question.distribution.map((item) => item.count));
                          const mean = question.mean == null ? null : Number(question.mean);
                          return (
                            <li key={question.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
                              <div className="flex flex-wrap items-start justify-between gap-4">
                                <h4 className="font-semibold text-[#0C356A]">{question.text}</h4>
                                {mean !== null && Number.isFinite(mean) && (
                                  <p className="shrink-0 rounded-xl bg-teal-50 px-3 py-2 text-right">
                                    <span className="block text-2xl font-bold text-teal-800">{mean.toFixed(2)}</span>
                                    <span className="text-xs text-slate-500">Average</span>
                                  </p>
                                )}
                              </div>
                              {!!question.distribution.length && (
                                <div className="mt-5 space-y-3">
                                  {question.distribution.map((item) => (
                                    <div key={item.value} className="grid grid-cols-[minmax(5rem,1fr)_minmax(0,2fr)_2.25rem] items-center gap-3 text-sm">
                                      <span className="wrap-anywhere text-slate-700">{item.label}</span>
                                      <div aria-hidden="true" className="h-2 overflow-hidden rounded-full bg-slate-100">
                                        <div className="h-full rounded-full bg-teal-600" style={{ width: `${(item.count / max) * 100}%` }} />
                                      </div>
                                      <span className="text-right font-medium text-slate-700">{item.count}</span>
                                    </div>
                                  ))}
                                </div>
                              )}
                              {question.type === "text" && (
                                <p className="mt-4 border-t border-slate-100 pt-4 text-sm text-slate-500">
                                  Find written responses by office on the Comments page.
                                </p>
                              )}
                            </li>
                          );
                      })}
                    </ul>
                  </section>
                );
              })}
              {!currentModule && hasIndividualResponses && (
                <section className="space-y-4">
                  <div>
                    <h2 className="text-xl font-semibold text-[#0C356A]">Individual submitted evaluations</h2>
                    <p className="mt-1 text-sm text-slate-500">
                      Responses are shown without evaluator identity. Email addresses in written answers are redacted.
                    </p>
                  </div>
                  {loadingIndividualResponses && <AdminLoadingSkeleton label="Loading individual evaluations…" className="p-4" />}
                  {!loadingIndividualResponses && selectedIndividualResponses?.length === 0 && (
                    <p className="text-sm text-slate-600">No individual evaluations are available.</p>
                  )}
                  {selectedIndividualResponses?.map((response, index) => (
                    <details key={index} className="group overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                      <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-3 px-5 py-4 font-semibold text-[#0C356A] hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 [&::-webkit-details-marker]:hidden">
                        <span>Anonymous response {index + 1}</span>
                        <span className="flex items-center gap-3 text-sm">
                          {response.mean_score !== undefined && <span className="text-teal-800">Mean {response.mean_score?.toFixed(2) ?? "N/A"}</span>}
                          <span aria-hidden="true" className="transition-transform group-open:rotate-180">⌄</span>
                        </span>
                      </summary>
                      <div className="border-t border-slate-100 px-5 pb-3">
                        {response.total_score !== undefined && (
                          <div className="mt-3 rounded-lg bg-teal-50 p-4 text-sm text-teal-950">
                            <p className="font-semibold">
                              Total: {response.total_score === null ? "N/A" : `${response.total_score.toFixed(2)} points`}
                              <span className="mx-2 text-teal-700">·</span>
                              Performance score: {response.mean_score?.toFixed(2) ?? "N/A"}
                            </p>
                            {!!response.section_scores?.length && (
                              <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-teal-900">
                                {response.section_scores.map((section) => (
                                  <li key={section.section_id}>
                                    {section.title}: {section.score.toFixed(2)}
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                        <dl className="mt-3 divide-y divide-slate-100">
                          {response.answers.map((answer, answerIndex) => (
                            <div key={`${answer.question}-${answerIndex}`} className="grid gap-1 py-3 sm:grid-cols-[minmax(12rem,1fr)_2fr] sm:gap-4">
                              <dt className="text-sm font-medium text-slate-600">{answer.question}</dt>
                              <dd className="whitespace-pre-wrap text-sm text-slate-800">
                                {Array.isArray(answer.answer) ? answer.answer.join(", ") : answer.answer}
                                {answer.score !== null && answer.score !== undefined && (
                                  <span className="mt-1 block text-xs font-medium text-teal-800">
                                    Score: {answer.score.toFixed(2)} points
                                  </span>
                                )}
                              </dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    </details>
                  ))}
                </section>
              )}
            </div>
            {pageCount > 1 && (
              <nav aria-label="Results pages" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm">
                <p aria-live="polite" className="text-slate-700">
                  Page {currentPage + 1} of {pageCount} · {currentModule?.title ?? "Individual submitted evaluations"}
                </p>
                <div className="flex gap-2">
                  <button type="button" disabled={currentPage === 0} onClick={() => setModulePage(currentPage - 1)}
                    className="rounded-lg border border-slate-300 px-3 py-2 font-semibold hover:bg-slate-50 disabled:opacity-40">
                    Previous
                  </button>
                  <button type="button" disabled={currentPage >= pageCount - 1} onClick={() => setModulePage(currentPage + 1)}
                    className="rounded-lg border border-slate-300 px-3 py-2 font-semibold hover:bg-slate-50 disabled:opacity-40">
                    Next
                  </button>
                </div>
              </nav>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
