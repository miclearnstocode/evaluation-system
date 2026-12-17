"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { evaluationDraftKey } from "./evaluation-draft";
import EvaluatorHeader from "./evaluator-header";
import { StartWalkthroughButton, useIsWalkthroughAwaiting, useWalkthroughAction } from "../components/walkthrough";
import { apiFetch } from "../lib/api";
import { getTargetLocationLabel, type TargetType } from "../lib/targets";

type Evaluation = {
  cycle_id: number | null;
  target_id: number;
  target_type: TargetType;
  target_name: string;
  office_head_name?: string | null;
  campus_name: string | null;
  is_central: boolean | number;
  submitted: boolean;
};
type EvaluationTarget = Omit<Evaluation, "cycle_id" | "submitted">;

function evaluationKey(evaluation: Evaluation) {
  return `${evaluation.cycle_id ?? "none"}:${evaluation.target_id}`;
}

const targetGroupLabels: Record<TargetType, string> = {
  vice_president: "Vice Presidents",
  campus_administrator: "Campus Administrators",
  satellite_college_director: "Satellite College Directors",
  director: "Directors",
  rde_director: "RDE Directors",
  rde_center_director: "RDE Center Directors",
  office: "Head of Offices",
};

function isEvaluationTarget(value: unknown): value is EvaluationTarget {
  if (typeof value !== "object" || value === null) return false;
  return (
    "target_id" in value && typeof value.target_id === "number" &&
    "target_type" in value && typeof value.target_type === "string" && value.target_type in targetGroupLabels &&
    "target_name" in value && typeof value.target_name === "string" &&
    "campus_name" in value && (typeof value.campus_name === "string" || value.campus_name === null) &&
    "is_central" in value && (typeof value.is_central === "boolean" || typeof value.is_central === "number") &&
    (!("office_head_name" in value) || typeof value.office_head_name === "string" || value.office_head_name === null)
  );
}

function isEvaluation(value: unknown): value is Evaluation {
  return (
    isEvaluationTarget(value) &&
    "cycle_id" in value && (typeof value.cycle_id === "number" || value.cycle_id === null) &&
    "submitted" in value && typeof value.submitted === "boolean"
  );
}

function normalizeEvaluationTargets(value: unknown) {
  if (typeof value !== "object" || value === null) {
    throw new Error("The evaluation targets response was invalid. Refresh and try again.");
  }

  const response = value as Record<string, unknown>;
  const evaluatorId = typeof response.evaluator_id === "number" && Number.isInteger(response.evaluator_id)
    ? response.evaluator_id
    : null;

  if (
    Array.isArray(response.cycles) &&
    response.cycles.every((cycle) =>
      typeof cycle === "object" && cycle !== null &&
      "cycle_id" in cycle && typeof cycle.cycle_id === "number"
    ) &&
    Array.isArray(response.targets) &&
    response.targets.every(isEvaluationTarget) &&
    Array.isArray(response.submitted) &&
    response.submitted.every((item) =>
      typeof item === "object" && item !== null &&
      "cycle_id" in item && typeof item.cycle_id === "number" &&
      "target_id" in item && typeof item.target_id === "number"
    )
  ) {
    return {
      evaluatorId,
      cycles: response.cycles as { cycle_id: number }[],
      targets: response.targets,
      submitted: response.submitted as { cycle_id: number; target_id: number }[],
    };
  }

  if (Array.isArray(response.items) && response.items.every(isEvaluation)) {
    const items = response.items;
    return {
      evaluatorId,
      cycles: [...new Set(items.flatMap((item) => item.cycle_id === null ? [] : [item.cycle_id]))]
        .map((cycle_id) => ({ cycle_id })),
      targets: [...new Map(items.map((item) => [item.target_id, {
        target_id: item.target_id,
        target_type: item.target_type,
        target_name: item.target_name,
        office_head_name: item.office_head_name,
        campus_name: item.campus_name,
        is_central: item.is_central,
      }])).values()],
      submitted: items.flatMap((item) =>
        item.cycle_id !== null && item.submitted
          ? [{ cycle_id: item.cycle_id, target_id: item.target_id }]
          : [],
      ),
    };
  }

  throw new Error("The evaluation targets response was incomplete. Refresh and try again.");
}

const statusStyles = {
  Completed: "bg-slate-100 text-slate-700 ring-slate-300",
  "No open cycle": "bg-slate-100 text-slate-700 ring-slate-300",
  "In progress": "bg-orange-50 text-orange-800 ring-orange-200",
  "Not started": "bg-green-50 text-green-800 ring-green-200",
};

function EvaluationDashboardSkeleton() {
  return (
    <div role="status">
      <span className="sr-only">Loading evaluation targets and submitted evaluations…</span>
      <div aria-hidden="true" className="grid gap-5 motion-safe:animate-pulse sm:gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
        <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white">
          <div className="space-y-2 border-b border-slate-100 px-5 py-5 sm:px-6">
            <div className="h-6 w-52 max-w-full rounded bg-slate-200" />
            <div className="h-3 w-44 max-w-full rounded bg-slate-100" />
          </div>
          <div className="space-y-3 p-5 sm:p-6">
            <div className="h-3 w-28 rounded bg-slate-200" />
            <div className="h-12 rounded-xl bg-slate-100" />
            <div className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-3">
              {[1, 2, 3, 4].map((row) => (
                <div key={row} className="flex items-center justify-between gap-4 rounded-xl bg-white p-3">
                  <div className="flex-1 space-y-2">
                    <div className="h-3 w-2/3 rounded bg-slate-200" />
                    <div className="h-3 w-1/2 rounded bg-slate-100" />
                  </div>
                  <div className="h-5 w-16 shrink-0 rounded-full bg-slate-100" />
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white">
          <div className="border-b border-slate-100 px-5 py-5 sm:px-6 lg:pb-12">
            <div className="h-6 w-44 max-w-full rounded bg-slate-200" />
          </div>
          <div className="m-4 space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-3 sm:m-5">
            {[1, 2, 3].map((row) => (
              <div key={row} className="space-y-2 rounded-xl border border-slate-100 bg-white p-4">
                <div className="h-3 w-2/3 rounded bg-slate-200" />
                <div className="h-3 w-1/2 rounded bg-slate-100" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function MyEvaluationsPage() {
  const router = useRouter();
  const advanceWalkthrough = useWalkthroughAction();
  const guideStartingEvaluation = useIsWalkthroughAwaiting("open-evaluation");
  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const [drafts, setDrafts] = useState<Set<string>>(() => new Set());
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [selectedEvaluationKey, setSelectedEvaluationKey] = useState("");
  const [error, setError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [loading, setLoading] = useState(true);

  const comboboxRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const targetDialogRef = useRef<HTMLDialogElement>(null);

  const selected = evaluations.find((evaluation) => evaluationKey(evaluation) === selectedEvaluationKey);

  const submittedEvaluations = useMemo(() => {
    return evaluations.filter((evaluation) => evaluation.submitted);
  }, [evaluations]);

  function locationOf(evaluation: Evaluation) {
    return getTargetLocationLabel(evaluation.campus_name, Boolean(evaluation.is_central));
  }

  function labelOf(evaluation: Evaluation) {
    return `${evaluation.target_name} — ${locationOf(evaluation)}`;
  }

  const normalizedQuery = query.trim().toLocaleLowerCase();
  const { targetGroups, filteredEvaluations } = useMemo(() => {
    const matches = evaluations.filter((evaluation) =>
      [
        evaluation.target_name,
        evaluation.office_head_name ?? "",
        getTargetLocationLabel(evaluation.campus_name, Boolean(evaluation.is_central)),
        targetGroupLabels[evaluation.target_type] ?? "Other targets",
      ].some((value) => value.toLocaleLowerCase().includes(normalizedQuery)),
    );
    const grouped = new Map<string, Evaluation[]>();
    for (const evaluation of matches) {
      const label = targetGroupLabels[evaluation.target_type] ?? "Other targets";
      const group = grouped.get(label) ?? [];
      group.push(evaluation);
      grouped.set(label, group);
    }

    const ordered: Evaluation[] = [];
    const targetGroups = [...grouped].map(([label, entries]) => ({
      label,
      options: entries.map((evaluation) => ({ evaluation, index: ordered.push(evaluation) - 1 })),
    }));
    return { targetGroups, filteredEvaluations: ordered };
  }, [evaluations, normalizedQuery]);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    let refreshDrafts: (() => void) | undefined;
    apiFetch<unknown>("/api/evaluator/targets", { signal: controller.signal })
      .then(async (response) => {
        if (!active) return;
        const data = normalizeEvaluationTargets(response);
        const submitted = new Set(
          data.submitted.map(({ cycle_id, target_id }) => `${cycle_id}:${target_id}`),
        );
        const evaluations = data.cycles.length
          ? data.cycles.flatMap(({ cycle_id }) =>
              data.targets.map((target) => ({
                ...target,
                cycle_id,
                submitted: submitted.has(`${cycle_id}:${target.target_id}`),
              })),
            )
          : data.targets.map((target) => ({ ...target, cycle_id: null, submitted: false }));
        setEvaluations(evaluations);
        const evaluatorId = data.evaluatorId ?? (
          await apiFetch<{ id: number }>("/api/auth/me", { signal: controller.signal }).then((account) => account.id).catch(() => null)
        );
        if (!active || typeof evaluatorId !== "number" || !Number.isInteger(evaluatorId)) return;

        refreshDrafts = () => {
          const saved = new Set<string>();
          for (const evaluation of evaluations) {
            if (evaluation.submitted || evaluation.cycle_id === null) continue;
            try {
              const raw = window.localStorage.getItem(
                evaluationDraftKey(evaluatorId, evaluation.cycle_id, evaluation.target_id),
              );
              if (!raw) continue;
              const draft = JSON.parse(raw);
              if (Object.keys(draft?.answers ?? {}).length || Object.keys(draft?.screening ?? {}).length) {
                saved.add(evaluationKey(evaluation));
              }
            } catch {
              // Ignore drafts this browser cannot read.
            }
          }
          setDrafts(saved);
        };
        refreshDrafts();
        window.addEventListener("storage", refreshDrafts);
        window.addEventListener("pageshow", refreshDrafts);
      })
      .catch((requestError: Error) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
      if (refreshDrafts) {
        window.removeEventListener("storage", refreshDrafts);
        window.removeEventListener("pageshow", refreshDrafts);
      }
    };
  }, [loadAttempt]);

  // Close the list when clicking outside the combobox.
  useEffect(() => {
    function handlePointerDown(event: PointerEvent) {
      if (comboboxRef.current && !comboboxRef.current.contains(event.target as Node)) {
        setOpen(false);
        setQuery("");
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, []);

  // Keep the highlighted option visible while using the keyboard.
  useEffect(() => {
    const list = listRef.current;
    const option = list?.querySelector<HTMLElement>(`[data-index="${activeIndex}"]`);
    if (!open || !list || !option) return;
    const viewport = list.getBoundingClientRect();
    const row = option.getBoundingClientRect();
    if (row.top < viewport.top) list.scrollTop += row.top - viewport.top;
    else if (row.bottom > viewport.bottom) list.scrollTop += row.bottom - viewport.bottom;
  }, [activeIndex, open]);

  useEffect(() => {
    const dialog = targetDialogRef.current;
    if (selected && dialog && !dialog.open) dialog.showModal();
  }, [selected]);

  function chooseEvaluation(evaluation: Evaluation) {
    setSelectedEvaluationKey(evaluationKey(evaluation));
    setQuery("");
    setOpen(false);
  }

  function closeTargetDialog() {
    targetDialogRef.current?.close();
  }

  function resetTargetSelection() {
    setSelectedEvaluationKey("");
    setQuery("");
    setActiveIndex(0);
    inputRef.current?.focus();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
      } else if (filteredEvaluations.length > 0) {
        setActiveIndex((index) => (index + 1) % filteredEvaluations.length);
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
      } else if (filteredEvaluations.length > 0) {
        setActiveIndex((index) => (index - 1 + filteredEvaluations.length) % filteredEvaluations.length);
      }
    } else if (event.key === "Enter") {
      if (open && filteredEvaluations[activeIndex]) {
        event.preventDefault();
        chooseEvaluation(filteredEvaluations[activeIndex]);
      }
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        setOpen(false);
        setQuery("");
      }
    } else if (event.key === "Tab") {
      setOpen(false);
      setQuery("");
    }
  }

  function startSelectedEvaluation() {
    if (!selected || selected.submitted || selected.cycle_id === null) return;
    closeTargetDialog();
    const params = new URLSearchParams({
      cycleId: String(selected.cycle_id),
      targetId: String(selected.target_id),
    });
    if (advanceWalkthrough?.("open-evaluation")) params.set("walkthrough", "open-evaluation");
    router.push(`/evaluation/registrar/?${params}`);
  }

  function targetStatus(evaluation: Evaluation): keyof typeof statusStyles {
    if (evaluation.submitted) return "Completed";
    if (evaluation.cycle_id === null) return "No open cycle";
    return drafts.has(evaluationKey(evaluation)) ? "In progress" : "Not started";
  }

  const selectedStatus = selected ? targetStatus(selected) : "No open cycle";
  const selectedActionStyle = {
    "Not started": "bg-green-700 text-white hover:bg-green-800",
    "In progress": "bg-orange-700 text-white hover:bg-orange-800",
    Completed: "bg-slate-200 text-slate-700",
    "No open cycle": "bg-slate-200 text-slate-700",
  }[selectedStatus];

  const readyCount = evaluations.filter(evaluation => !evaluation.submitted && evaluation.cycle_id !== null).length;
  const listboxId = "target-listbox";
  const activeOptionId = open && filteredEvaluations[activeIndex] ? `target-option-${activeIndex}` : undefined;
  const inputValue = open ? query : selected ? labelOf(selected) : "";
  const placeholder = loading
    ? "Loading targets…"
    : open && selected
      ? labelOf(selected)
      : "Search eligible targets";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <EvaluatorHeader currentPage="evaluations" />
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:space-y-7 sm:px-6 sm:py-10">
        <section aria-labelledby="evaluations-title" className="overflow-hidden rounded-3xl bg-linear-to-br from-capsu-banner-start via-capsu-banner-middle to-capsu-banner-end px-5 py-6 text-white shadow-xl shadow-slate-900/10 sm:p-8">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,23rem)] lg:items-center">
            <div>
              <h1 id="evaluations-title" className="text-3xl font-bold tracking-tight sm:text-4xl">My Evaluations</h1>
              <p className="mt-3 max-w-lg text-sm leading-6 text-teal-50/90 sm:text-base">
                Find an eligible office to evaluate or check which evaluations you submitted.
              </p>
              <div className="mt-4">
                <StartWalkthroughButton label="How to evaluate" />
              </div>
            </div>
            {!loading && !error && (
              <dl aria-label="Evaluation overview" className="grid grid-cols-2 gap-3">
                <div className="rounded-2xl bg-white px-4 py-3.5 text-[#0C356A] sm:px-5">
                  <dt className="text-xs font-semibold text-teal-800">Ready to evaluate</dt>
                  <dd className="mt-1 text-3xl font-bold tracking-tight tabular-nums">{readyCount}</dd>
                </div>
                <div className="rounded-2xl border border-white/25 bg-white/10 px-4 py-3.5 sm:px-5">
                  <dt className="text-xs font-semibold text-teal-50">Submitted</dt>
                  <dd className="mt-1 text-3xl font-bold tracking-tight tabular-nums">{submittedEvaluations.length}</dd>
                </div>
              </dl>
            )}
          </div>
        </section>

        <div className="flex items-start gap-3 rounded-2xl border border-teal-100 bg-teal-50/70 px-4 py-3 text-sm leading-6 text-teal-950 sm:items-center">
          <span aria-hidden="true" className="flex size-6 shrink-0 items-center justify-center rounded-full border border-teal-200 bg-white text-xs font-bold text-teal-800">i</span>
          <p>Your name, email address, and account ID are hidden in the Admin submission review.</p>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
              <circle cx="12" cy="12" r="10" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <div className="space-y-2">
              <p>{error}</p>
              <button type="button" className="text-sm font-semibold text-capsu-blue underline"
                onClick={() => { setError(""); setLoading(true); setLoadAttempt((attempt) => attempt + 1); }}>
                Try again
              </button>
            </div>
          </div>
        )}

        {loading ? <EvaluationDashboardSkeleton /> : (
          <div className={`grid items-start gap-5 sm:gap-6 ${!loading && !error ? "lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]" : ""}`}>
            <section aria-labelledby="target-picker-title" className="min-w-0 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-lg shadow-slate-900/5">
              <header className="border-b border-slate-100 px-5 py-5 sm:px-6">
                <h2 id="target-picker-title" className="text-xl font-bold tracking-tight text-[#0C356A]">Choose a target to evaluate</h2>
                <p className="mt-1 text-sm leading-6 text-slate-600">Search by office, office head, or campus.</p>
              </header>
              <div className="px-5 pb-5 pt-4 sm:px-6 sm:pb-6">
                <label htmlFor="target-selection" className="block text-sm font-semibold text-slate-700">
                  Evaluation target
                </label>
                <div ref={comboboxRef} className="relative mt-2">
                  <div className="relative">
                    {/* Leading search icon */}
                    <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-slate-400" aria-hidden="true">
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5">
                        <circle cx="11" cy="11" r="8" />
                        <line x1="21" y1="21" x2="16.65" y2="16.65" />
                      </svg>
                    </span>
                    <input
                      ref={inputRef}
                      id="target-selection"
                      type="text"
                      role="combobox"
                      aria-expanded={!loading && !error}
                      aria-controls={listboxId}
                      aria-autocomplete="list"
                      aria-activedescendant={activeOptionId}
                      autoComplete="off"
                      value={inputValue}
                      placeholder={placeholder}
                      disabled={loading}
                      onFocus={() => {
                        setOpen(true);
                        setActiveIndex(0);
                      }}
                      onClick={() => setOpen(true)}
                      onChange={(event) => {
                        setQuery(event.target.value);
                        setOpen(true);
                        setActiveIndex(0);
                      }}
                      onKeyDown={handleKeyDown}
                      className="block min-h-12 w-full rounded-2xl border border-slate-200 bg-slate-50 py-3 pl-11 pr-12 text-base text-slate-900 outline-none transition placeholder:text-slate-500 focus:border-teal-600 focus:bg-white focus:ring-4 focus:ring-teal-600/10 disabled:opacity-60 sm:text-sm"
                    />
                    <div className="absolute inset-y-0 right-0 flex items-center pr-1">
                      <button
                        type="button"
                        tabIndex={-1}
                        aria-label="Focus target search"
                        disabled={loading}
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => {
                          setOpen(true);
                          setActiveIndex(0);
                          inputRef.current?.focus();
                        }}
                        className="flex size-11 items-center justify-center rounded-full text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 disabled:opacity-50"
                      >
                        <svg
                          aria-hidden="true"
                          viewBox="0 0 20 20"
                          fill="currentColor"
                          className="h-4 w-4"
                        >
                          <path fillRule="evenodd" d="M5.22 7.22a.75.75 0 0 1 1.06 0L10 10.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 8.28a.75.75 0 0 1 0-1.06Z" clipRule="evenodd" />
                        </svg>
                      </button>
                    </div>
                  </div>

                  {!loading && !error && (
                    <ul
                      ref={listRef}
                      id={listboxId}
                      role="listbox"
                      aria-label="Evaluation targets"
                      className="mt-3 max-h-[min(25rem,48dvh)] w-full space-y-3 overflow-auto overscroll-contain rounded-2xl border border-slate-200 bg-slate-50 p-2"
                    >
                      {filteredEvaluations.length === 0 ? (
                        <li role="presentation" className="px-4 py-6 text-center text-sm text-slate-500">
                          {evaluations.length === 0
                            ? "No evaluation targets are available for your account."
                            : "No targets match your search."}
                        </li>
                      ) : (
                        targetGroups.map(({ label, options }) => (
                          <li key={label} role="presentation" className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                            <ul role="group" aria-label={label} className="p-1.5">
                              <li role="presentation" className="mb-1 rounded-lg bg-capsu-sky-tint px-3 py-2 text-sm font-semibold text-capsu-deep-blue">
                                {label}
                              </li>
                              {options.map(({ evaluation, index }) => {
                                  const key = evaluationKey(evaluation);
                                  const isActive = open && index === activeIndex;
                                  const isSelected = key === selectedEvaluationKey;
                                  return (
                                    <li
                                      key={key}
                                      id={`target-option-${index}`}
                                      data-index={index}
                                      role="option"
                                      aria-selected={isSelected}
                                      onMouseDown={(event) => event.preventDefault()}
                                      onMouseEnter={() => setActiveIndex(index)}
                                      onClick={() => chooseEvaluation(evaluation)}
                                      className={`flex min-h-14 cursor-pointer flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-xl border px-3 py-2.5 text-sm transition sm:flex-nowrap ${
                                        isSelected
                                          ? "border-teal-200 bg-teal-50"
                                          : isActive
                                            ? "border-transparent bg-teal-50/70"
                                            : "border-transparent hover:bg-slate-50"
                                      }`}
                                    >
                                      <span className="min-w-0">
                                        <span className={`block wrap-anywhere ${isSelected ? "font-semibold text-teal-900" : "font-medium text-slate-800"}`}>
                                          {evaluation.target_name}
                                        </span>
                                        <span className="mt-0.5 block wrap-anywhere text-xs text-slate-500">
                                          {evaluation.office_head_name ? `${evaluation.office_head_name} · ` : ""}
                                          {locationOf(evaluation)}
                                        </span>
                                      </span>
                                      <span
                                        className={`mt-0.5 inline-flex shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${statusStyles[targetStatus(evaluation)]}`}
                                      >
                                        {targetStatus(evaluation)}
                                      </span>
                                    </li>
                                  );
                              })}
                            </ul>
                          </li>
                        ))
                      )}
                    </ul>
                  )}
                </div>

                {!loading && !error && evaluations.length > 0 && evaluations.every((evaluation) => evaluation.cycle_id === null) && (
                  <p className="mt-4 flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4 shrink-0" aria-hidden="true">
                      <path d="M12 9v4" />
                      <path d="M12 17h.01" />
                      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                    </svg>
                    An evaluation cycle must be open before you can start a submission.
                  </p>
                )}

              </div>
            </section>

            {!loading && !error && (
              <section aria-labelledby="submitted-evaluations-title" className="flex min-w-0 flex-col overflow-hidden lg:self-stretch lg:contain-[size] rounded-3xl border border-slate-200 bg-white shadow-lg shadow-slate-900/5">
                <header className="shrink-0 border-b border-slate-100 px-5 py-5 sm:px-6 lg:pb-12">
                  <h2 id="submitted-evaluations-title" className="text-xl font-bold tracking-tight text-[#0C356A]">Submitted evaluations</h2>
                </header>
                {submittedEvaluations.length > 0 ? (
                  <div role="region" aria-labelledby="submitted-evaluations-title" tabIndex={0} className="m-4 min-h-0 max-h-[min(34rem,65dvh)] overflow-y-auto overscroll-y-contain rounded-2xl border border-slate-200 bg-slate-50/80 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 sm:m-5 lg:max-h-none lg:flex-1">
                    <ul className="space-y-3 p-3">
                      {submittedEvaluations.map(evaluation => (
                        <li key={evaluationKey(evaluation)} className="rounded-2xl border border-slate-200 bg-white p-4 transition hover:border-teal-200 hover:shadow-sm">
                          <p className="wrap-anywhere font-semibold leading-5 text-[#0C356A]">{evaluation.target_name}</p>
                          <div className="mt-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                            <p className="wrap-anywhere text-xs font-medium text-slate-600">
                              {[evaluation.office_head_name, locationOf(evaluation)].filter(Boolean).join(" · ")}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="px-5 py-6 text-sm leading-6 text-slate-600 sm:px-6">Your submitted evaluations will appear here.</p>
                )}
              </section>
            )}
          </div>
        )}
      </main>

      <dialog
        ref={targetDialogRef}
        aria-labelledby="target-dialog-title"
        aria-describedby={guideStartingEvaluation ? "target-dialog-details target-dialog-guide" : "target-dialog-details"}
        onClose={resetTargetSelection}
        onClick={event => {
          if (event.target === event.currentTarget) closeTargetDialog();
        }}
        className="m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md overflow-y-auto overscroll-contain rounded-3xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl backdrop:bg-slate-950/50 backdrop:backdrop-blur-sm"
      >
        {selected && (
          <div>
            <header className="border-b border-teal-100 bg-teal-50/80 px-5 py-5 sm:px-6">
              <h2 id="target-dialog-title" className="wrap-anywhere text-xl font-bold tracking-tight text-[#0C356A]">
                {selected.target_name}
              </h2>
              <p id="target-dialog-details" className="mt-2 wrap-anywhere text-sm leading-6 text-slate-600">
                {[selected.office_head_name, locationOf(selected)].filter(Boolean).join(" · ")}
              </p>
            </header>
            <div className="space-y-4 px-5 py-5 sm:px-6">
              {guideStartingEvaluation && (
                <div id="target-dialog-guide" className="rounded-xl border border-teal-300 bg-teal-50 px-3.5 py-2.5 text-sm leading-6 text-teal-950">
                  <p className="font-semibold">Walkthrough · Start an evaluation</p>
                  <p>
                    {selected.submitted || selected.cycle_id === null
                      ? "Tap Back to targets and choose an office marked Not started or In progress."
                      : "Tap the highlighted Begin or Continue button to open the form and continue to the scoring step."}
                  </p>
                </div>
              )}
              {selected.cycle_id === null && !selected.submitted && (
                <p className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">
                  An evaluation cycle must be open before you can start.
                </p>
              )}
              <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <button
                  type="button"
                  onClick={closeTargetDialog}
                  className="inline-flex min-h-11 items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:border-teal-400 hover:text-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                >
                  Back to targets
                </button>
                <button
                  type="button"
                  disabled={selected.submitted || selected.cycle_id === null}
                  onClick={startSelectedEvaluation}
                  className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold shadow-sm transition ${selectedActionStyle} focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-60 ${guideStartingEvaluation && !selected.submitted && selected.cycle_id !== null ? "ring-2 ring-teal-500 ring-offset-2" : ""}`}
                >
                  {selected.submitted || selected.cycle_id === null
                    ? targetStatus(selected)
                    : drafts.has(evaluationKey(selected)) ? "Continue" : "Begin"}
                  {(!selected.submitted && selected.cycle_id !== null) && <span aria-hidden="true">→</span>}
                </button>
              </div>
            </div>
          </div>
        )}
      </dialog>
    </div>
  );
}
