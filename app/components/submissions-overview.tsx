"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import { getTargetLocationLabel, TARGET_TYPE_LABELS, type TargetType } from "../lib/targets";
import ReviewPageHeader from "./review-page-header";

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
  evaluator_id?: number;
  evaluator_name?: string;
  submitted: boolean;
  response_enabled?: boolean;
  total_score?: number | string | null;
  mean_score?: number | string | null;
};
type SectionMean = { section_id: number; title: string; mean_score: number | null };
type SubmissionData = {
  items: EvaluatorData[];
  office_mean?: number | null;
  section_means?: SectionMean[];
};
type RosterEntry = { evaluator: EvaluatorData; id: number; name: string; marker: string };

function targetSubtitle(target: Target, isSuperAdmin: boolean) {
  return isSuperAdmin
    ? target.office_head_name?.trim()
    : getTargetLocationLabel(target.campus_name, Boolean(target.is_central));
}

function getAvatarColor(name: string) {
  const colors = ["bg-blue-100 text-blue-600", "bg-teal-100 text-teal-600", "bg-indigo-100 text-indigo-600", "bg-purple-100 text-purple-600"];
  const charCode = name.charCodeAt(0) || 0;
  return colors[charCode % colors.length];
}

function getInitials(name: string) {
  return name.trim().split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();
}

function scoreLabel(score: number | string | null | undefined) {
  if (score === null || score === undefined) return "—";
  const number = Number(score);
  return Number.isFinite(number) ? number.toFixed(2) : "—";
}

function areaTitleLines(title: string) {
  const words = title.trim().split(/\s+/).filter(Boolean).map(word =>
    word.length > 10 ? `${word.slice(0, 9)}…` : word,
  );
  const lines: string[] = [];
  let line = "";

  for (const word of words) {
    const candidate = line ? `${line} ${word}` : word;
    if (candidate.length > 11 && line) {
      lines.push(line);
      line = word;
    } else {
      line = candidate;
    }
  }
  if (line) lines.push(line);
  if (lines.length > 2) {
    lines[1] = `${lines[1].slice(0, 9)}…`;
  }
  return lines.slice(0, 2);
}

function AreaMeanScores({
  sections,
  officeMean,
}: {
  sections: SectionMean[];
  officeMean: number | null;
}) {
  const [hoveredSectionId, setHoveredSectionId] = useState<number | null>(null);
  const [focusedSectionId, setFocusedSectionId] = useState<number | null>(null);
  const scoredSections = sections.filter(
    (section): section is SectionMean & { mean_score: number } =>
      section.mean_score !== null && Number.isFinite(section.mean_score),
  );
  const lowest = scoredSections.length
    ? Math.min(...scoredSections.map(section => section.mean_score))
    : null;
  const highest = scoredSections.length
    ? Math.max(...scoredSections.map(section => section.mean_score))
    : null;
  const perRing = 10;
  const innerRadius = 132;
  const ringSpacing = 70;
  const ringCount = Math.max(1, Math.ceil(sections.length / perRing));
  const outerRadius = innerRadius + (ringCount - 1) * ringSpacing;
  const center = outerRadius + 42;
  const nodes = sections.map((section, index) => {
    const ring = Math.floor(index / perRing);
    const ringSize = Math.min(perRing, sections.length - ring * perRing);
    const angle = ((index % perRing) / ringSize) * Math.PI * 2 - Math.PI / 2 + ring * 0.13;
    const radius = innerRadius + ring * ringSpacing;
    const isLowest = section.mean_score !== null && section.mean_score === lowest;
    const isHighest = section.mean_score !== null && section.mean_score === highest;
    return {
      ...section,
      x: center + Math.cos(angle) * radius,
      y: center + Math.sin(angle) * radius,
      badge: isLowest && isHighest
        ? "Lowest and highest"
        : isLowest
          ? "Lowest"
          : isHighest
            ? "Highest"
            : null,
      color: isLowest
        ? "fill-amber-100 stroke-amber-600"
        : isHighest
          ? "fill-teal-100 stroke-teal-600"
          : section.mean_score === null
            ? "fill-slate-100 stroke-slate-300"
            : "fill-blue-100 stroke-blue-500",
    };
  });
  const activeSectionId = hoveredSectionId ?? focusedSectionId;
  const orderedNodes = activeSectionId === null
    ? nodes
    : [...nodes.filter(node => node.section_id !== activeSectionId), ...nodes.filter(node => node.section_id === activeSectionId)];

  return (
    <section aria-labelledby="area-mean-scores-title" className="border-b border-slate-200 px-5 py-5 sm:px-6">
      <div>
        <h3 id="area-mean-scores-title" className="font-semibold text-[#1F3A5F]">Mean score by area</h3>
        <p className="mt-1 text-xs text-slate-600">Area scores connect to the overall office mean.</p>
      </div>
      <svg
        viewBox={`0 0 ${center * 2} ${center * 2}`}
        role="group"
        aria-labelledby="area-mean-scores-title"
        className="mx-auto mt-3 block w-full max-w-xl"
      >
        <g aria-hidden="true">
          {nodes.map(node => (
            <line
              key={node.section_id}
              x1={center}
              y1={center}
              x2={node.x}
              y2={node.y}
              className="stroke-slate-300"
              strokeDasharray="4 5"
            />
          ))}
          <circle cx={center} cy={center} r={58} className="fill-teal-50 stroke-teal-300" strokeWidth={2} />
          <text x={center} y={center - 8} textAnchor="middle" className="fill-teal-800 text-[11px] font-semibold">
            Office mean
          </text>
          <text x={center} y={center + 18} textAnchor="middle" className="fill-[#1F3A5F] text-[24px] font-bold tabular-nums">
            {scoreLabel(officeMean)}
          </text>
        </g>
        {orderedNodes.map(node => (
          <g
            key={node.section_id}
            tabIndex={0}
            role="img"
            aria-label={`${node.title}: mean score ${scoreLabel(node.mean_score)}`}
            className="group"
            onPointerEnter={() => setHoveredSectionId(node.section_id)}
            onPointerLeave={() => setHoveredSectionId(null)}
            onFocus={() => setFocusedSectionId(node.section_id)}
            onBlur={() => setFocusedSectionId(null)}
            style={{ zIndex: activeSectionId === node.section_id ? 99999 : undefined }}
          >
            <circle
              cx={node.x}
              cy={node.y}
              r={38}
              className={`${node.color} transition group-hover:stroke-3 group-focus-visible:stroke-3`}
            />
            <text
              x={node.x}
              y={node.y - (areaTitleLines(node.title).length > 1 ? 8 : 3)}
              textAnchor="middle"
              className="fill-slate-800 text-[7px] font-semibold"
            >
              {areaTitleLines(node.title).map((line, index) => (
                <tspan key={index} x={node.x} dy={index === 0 ? 0 : 9}>{line}</tspan>
              ))}
            </text>
            <text
              x={node.x}
              y={node.y + 24}
              textAnchor="middle"
              className="fill-slate-900 text-[9px] font-bold tabular-nums"
            >
              {scoreLabel(node.mean_score)}
            </text>
            <foreignObject
              x={Math.max(4, Math.min(center * 2 - 204, node.x + (node.x < center ? 42 : -204)))}
              y={Math.max(4, Math.min(center * 2 - 100, node.y - 48))}
              width={200}
              height={96}
              aria-hidden="true"
              className="pointer-events-none opacity-0 transition-opacity group-hover:pointer-events-auto group-hover:opacity-100 group-focus-visible:pointer-events-auto group-focus-visible:opacity-100"
              style={{ zIndex: activeSectionId === node.section_id ? 99999 : undefined }}
            >
              <div className="h-full overflow-hidden rounded-2xl border border-slate-200 bg-white p-3">
                <p className="text-xs font-semibold leading-4 text-slate-800">{node.title}</p>
                <div className="mt-1.5 flex items-center justify-between gap-2">
                  {node.badge ? (
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      node.badge === "Lowest" || node.badge === "Lowest and highest"
                        ? "bg-amber-100 text-amber-900"
                        : "bg-teal-100 text-teal-900"
                    }`}>
                      {node.badge}
                    </span>
                  ) : <span />}
                  <span className="text-sm font-bold tabular-nums text-[#1F3A5F]">
                    {scoreLabel(node.mean_score)}
                  </span>
                </div>
              </div>
            </foreignObject>
          </g>
        ))}
      </svg>
      {!sections.length && <p className="mt-4 text-sm text-slate-600">No area scores are available yet.</p>}
    </section>
  );
}

export function SubmissionsOverview({ audience = "admin" }: { audience?: "admin" | "super_admin" }) {
  const isSuperAdmin = audience === "super_admin";
  const [cycles, setCycles] = useState<Cycle[]>([]);
  const [targets, setTargets] = useState<Target[]>([]);
  const [cycleId, setCycleId] = useState("");
  const [targetId, setTargetId] = useState("");
  
  const [evaluators, setEvaluators] = useState<EvaluatorData[]>([]);
  const [officeMean, setOfficeMean] = useState<number | null>(null);
  const [sectionMeans, setSectionMeans] = useState<SectionMean[]>([]);
  const [submissionRevision, setSubmissionRevision] = useState(0);
  const [updatingEvaluatorId, setUpdatingEvaluatorId] = useState<number | null>(null);
  
  const [loadedSubmissionKey, setLoadedSubmissionKey] = useState("");
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const optionsRequest = isSuperAdmin
      ? apiFetch<{ cycles: Cycle[]; targets: Target[] }>("/api/admin/results/options")
      : Promise.all([
          apiFetch<{ items: Cycle[] }>("/api/admin/cycles"),
          apiFetch<{ items: Target[] }>("/api/admin/targets"),
        ]).then(([cycleData, targetData]) => ({
          cycles: cycleData.items,
          targets: targetData.items,
        }));
    optionsRequest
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
  }, [isSuperAdmin]);

  const selectedCycle = cycles.find((cycle) => String(cycle.id) === cycleId);
  const availableTargets = targets.filter((target) => selectedCycle?.target_ids.includes(target.id));
  const submissionRequestKey = `${cycleId}:${targetId}:${submissionRevision}`;
  const loadingSubmissions = Boolean(cycleId && targetId) && loadedSubmissionKey !== submissionRequestKey;

  useEffect(() => {
    if (!cycleId || !targetId) return;
    let active = true;
    apiFetch<SubmissionData>(
      `${isSuperAdmin ? "/api/admin/super-admin/submissions" : "/api/admin/submissions"}?cycle_id=${encodeURIComponent(cycleId)}&target_id=${encodeURIComponent(targetId)}`,
    )
      .then((data) => {
        if (active) {
          setEvaluators([...data.items].sort((a, b) => Number(b.submitted) - Number(a.submitted)));
          if (isSuperAdmin) {
            setOfficeMean(data.office_mean ?? null);
            setSectionMeans(data.section_means ?? []);
          }
        }
      })
      .catch((requestError: Error) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoadedSubmissionKey(submissionRequestKey); });
    return () => { active = false; };
  }, [cycleId, isSuperAdmin, submissionRequestKey, targetId]);

  function resetSelection() {
    setError("");
    setEvaluators([]);
    setOfficeMean(null);
    setSectionMeans([]);
    setLoadedSubmissionKey("");
  }

  async function toggleEvaluatorResponse(evaluatorId: number, enabled: boolean) {
    setError("");
    setUpdatingEvaluatorId(evaluatorId);
    try {
      await apiFetch("/api/admin/submissions/response-status", {
        method: "PATCH",
        body: JSON.stringify({
          cycle_id: Number(cycleId),
          target_id: Number(targetId),
          evaluator_id: evaluatorId,
          enabled,
        }),
      });
      setSubmissionRevision(revision => revision + 1);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The evaluator response could not be updated.");
    } finally {
      setUpdatingEvaluatorId(null);
    }
  }

  const currentTarget = availableTargets.find((target) => String(target.id) === targetId);
  const currentTargetSubtitle = currentTarget && targetSubtitle(currentTarget, isSuperAdmin);
  const roster: RosterEntry[] = evaluators.map((evaluator, index) => {
    const number = evaluator.evaluator_number ?? index + 1;
    const name = isSuperAdmin ? `Evaluator ${number}` : evaluator.evaluator_name?.trim() || `Evaluator ${number}`;
    return {
      evaluator,
      id: !isSuperAdmin && evaluator.evaluator_id !== undefined ? evaluator.evaluator_id : number,
      name,
      marker: isSuperAdmin ? String(number) : getInitials(name),
    };
  });
  const visibleRoster = isSuperAdmin
    ? roster.filter(({ evaluator }) => evaluator.submitted && evaluator.response_enabled)
    : roster;
  const submittedCount = evaluators.filter(
    evaluator => evaluator.submitted && (!isSuperAdmin || evaluator.response_enabled),
  ).length;
  const pendingCount = evaluators.filter(evaluator => !evaluator.submitted).length;

  return (
    <div className="mx-auto max-w-7xl space-y-7">
      <ReviewPageHeader
        title={isSuperAdmin ? "Submission Review" : "Review Submissions"}
        description={isSuperAdmin
          ? "Review submission status and area mean scores by office."
          : "Select a cycle and office to enable or disable evaluator responses."}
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

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(15rem,18rem)_minmax(0,1fr)]">
        <aside aria-labelledby="review-targets-title" className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 bg-slate-50 px-5 py-4">
            <h2 id="review-targets-title" className="font-semibold text-[#1F3A5F]">Evaluation targets</h2>
            {selectedCycle && (
              <p className="mt-1 text-xs text-slate-600">{availableTargets.length} in this cycle</p>
            )}
          </div>
          {availableTargets.length === 0 ? (
            <p className="px-5 py-5 text-sm text-slate-600">
              {loadingOptions ? "Loading targets…" : selectedCycle ? "This cycle has no evaluation targets." : "No cycle selected."}
            </p>
          ) : (
            <ul className="max-h-64 space-y-1 overflow-y-auto p-2 xl:max-h-144">
              {availableTargets.map((target) => {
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
                        {[TARGET_TYPE_LABELS[target.target_type], targetSubtitle(target, isSuperAdmin)].filter(Boolean).join(" \u00b7 ")}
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
            <h2 id="review-office-title" className="text-xl font-bold tracking-tight text-[#1F3A5F]">
              {currentTarget?.name ?? "Office review"}
            </h2>
            {currentTargetSubtitle && (
              <p className="mt-1 text-sm text-slate-600">
                {currentTargetSubtitle}
              </p>
            )}
          </div>

          {loadingOptions || loadingSubmissions ? (
            <p role="status" className="px-5 py-8 text-sm text-slate-600 sm:px-6">Loading submissions…</p>
          ) : !currentTarget ? (
            <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">
              {cycles.length === 0 ? "No open or closed cycles are available for review." : "Select an evaluation target to view submissions."}
            </p>
          ) : error && evaluators.length === 0 ? (
            <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">Submission data is unavailable.</p>
          ) : (
            <div>
              {isSuperAdmin && (
                <>
                  <dl aria-label="Office submission summary" className="grid gap-3 border-b border-slate-100 bg-slate-50 px-5 py-4 sm:grid-cols-3 sm:px-6">
                    <div className="rounded-xl border border-teal-100 bg-teal-50 px-4 py-3">
                      <dt className="text-xs font-semibold text-teal-900">Office mean score</dt>
                      <dd className="mt-1 text-2xl font-bold text-teal-950 tabular-nums">{scoreLabel(officeMean)}</dd>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                      <dt className="text-xs font-semibold text-slate-600">Submitted</dt>
                      <dd className="mt-1 text-2xl font-bold text-[#1F3A5F] tabular-nums">{submittedCount}</dd>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                      <dt className="text-xs font-semibold text-slate-600">Pending</dt>
                      <dd className="mt-1 text-2xl font-bold text-[#1F3A5F] tabular-nums">{pendingCount}</dd>
                    </div>
                  </dl>

                  <AreaMeanScores sections={sectionMeans} officeMean={officeMean} />
                </>
              )}

              {visibleRoster.length === 0 ? (
                <p className="px-5 py-8 text-sm text-slate-600 sm:px-6">
                  {isSuperAdmin ? "No included evaluator responses for this target." : "No evaluators are listed for this target."}
                </p>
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
                            <span className="text-xs text-slate-700 tabular-nums">
                              {evaluator.response_enabled ? "Included in mean" : "Excluded from mean"}
                              {isSuperAdmin && evaluator.response_enabled && (
                                <> {" · "} Total {scoreLabel(evaluator.total_score)} {" · "} Mean {scoreLabel(evaluator.mean_score)}</>
                              )}
                            </span>
                          )}
                          {submitted && !isSuperAdmin && evaluator.evaluator_id !== undefined && (
                            <button
                              type="button"
                              onClick={() => toggleEvaluatorResponse(id, !evaluator.response_enabled)}
                              disabled={loadingSubmissions || updatingEvaluatorId !== null}
                              className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-wait disabled:opacity-60 ${
                                evaluator.response_enabled
                                  ? "border-rose-200 text-rose-700 hover:bg-rose-50"
                                  : "border-teal-200 text-teal-800 hover:bg-teal-50"
                              }`}
                            >
                              {updatingEvaluatorId === id
                                ? "Saving…"
                                : evaluator.response_enabled
                                  ? "Disable response"
                                  : "Enable response"}
                            </button>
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
