"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import EvaluatorHeader from "../evaluator-header";
import { groupEvaluationSections } from "../evaluation-modules";
import { apiFetch } from "../../lib/api";
import { getTargetLocationLabel } from "../../lib/targets";

type AnswerValue = string | number | string[];

type EvaluationSummary = {
  cycle_id: number;
  cycle_name: string;
  target_id: number;
  target_name: string;
  campus_name: string | null;
  is_central: boolean | number;
  survey_title: string;
  scores: {
    total_score: number | null;
    mean_score: number | null;
    section_count: number;
    section_scores: {
      section_id: number;
      title: string;
      score: number;
    }[];
  } | null;
  sections: {
    id: number;
    title: string;
    answers: {
      question_id: number;
      question: string;
      answer: AnswerValue;
    }[];
  }[];
};

function EvaluationSummaryContent() {
  const searchParams = useSearchParams();
  const cycleId = searchParams.get("cycleId") ?? "";
  const targetId = searchParams.get("targetId") ?? "";
  const [summary, setSummary] = useState<EvaluationSummary | null>(null);
  const [requestError, setRequestError] = useState<{ key: string; message: string } | null>(null);
  const [completedRequestKey, setCompletedRequestKey] = useState("");
  const [moduleIndex, setModuleIndex] = useState(0);
  const moduleHeading = useRef<HTMLHeadingElement>(null);
  const requestKey = `${cycleId}:${targetId}`;
  const invalidIdentifier = !cycleId || !targetId;

  useEffect(() => {
    if (invalidIdentifier) return;

    let active = true;
    apiFetch<EvaluationSummary>(
      `/api/evaluator/submissions?cycle_id=${encodeURIComponent(cycleId)}&target_id=${encodeURIComponent(targetId)}`,
    )
      .then((data) => {
        if (active) {
          setSummary(data);
          setModuleIndex(0);
        }
      })
      .catch((requestError: Error) => {
        if (active) setRequestError({ key: requestKey, message: requestError.message });
      })
      .finally(() => {
        if (active) setCompletedRequestKey(requestKey);
      });

    return () => {
      active = false;
    };
  }, [cycleId, invalidIdentifier, requestKey, targetId]);

  const loading = !invalidIdentifier && completedRequestKey !== requestKey;
  const visibleSummary =
    summary?.cycle_id === Number(cycleId) && summary.target_id === Number(targetId) ? summary : null;
  const sections = [...(visibleSummary?.sections ?? [])];
  for (const score of visibleSummary?.scores?.section_scores ?? []) {
    if (!sections.some((section) => section.id === score.section_id)) {
      sections.push({ id: score.section_id, title: score.title, answers: [] });
    }
  }
  const modules = groupEvaluationSections(sections);
  const currentModule = modules[moduleIndex];
  const scoresBySection = new Map(
    visibleSummary?.scores?.section_scores.map(score => [score.section_id, score.score]),
  );
  const error = invalidIdentifier
    ? "The evaluation could not be identified."
    : requestError?.key === requestKey
      ? requestError.message
      : "";

  function goToModule(index: number) {
    setModuleIndex(index);
    requestAnimationFrame(() => {
      moduleHeading.current?.focus({ preventScroll: true });
      moduleHeading.current?.scrollIntoView({ block: "start" });
    });
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <EvaluatorHeader currentPage="summary" />
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:space-y-8 sm:px-6 sm:py-10">
        <section aria-labelledby="submission-title" className="overflow-hidden rounded-3xl bg-linear-to-br from-[#15324C] via-[#17485A] to-[#0C645C] p-5 text-white shadow-xl shadow-slate-900/10 sm:p-8">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(15rem,22rem)] lg:items-center">
            <div className="min-w-0">
              <h1 id="submission-title" className="text-3xl font-bold tracking-tight sm:text-4xl">Your submitted answers</h1>
              {visibleSummary && (
                <div className="mt-4 space-y-1.5 text-sm leading-6 text-teal-50/90">
                  <p className="wrap-anywhere text-base font-semibold text-white">{visibleSummary.target_name}</p>
                  <p>
                    {getTargetLocationLabel(visibleSummary.campus_name, Boolean(visibleSummary.is_central))}
                    {" · "}
                    {visibleSummary.cycle_name}
                  </p>
                  <p className="wrap-anywhere">{visibleSummary.survey_title}</p>
                </div>
              )}
            </div>
            {!loading && visibleSummary && (
              visibleSummary.scores ? (
                <dl aria-label="Scores for this evaluation" className="grid grid-cols-2 gap-2.5 sm:gap-3">
                  <div className="min-w-0 rounded-2xl bg-white p-3.5 text-[#15324C] sm:p-4">
                    <dt className="text-xs font-semibold text-teal-800">Performance score</dt>
                    <dd className="mt-2 text-2xl font-bold tracking-tight tabular-nums sm:text-3xl">
                      {visibleSummary.scores.mean_score?.toFixed(2) ?? "N/A"}
                    </dd>
                  </div>
                  <div className="min-w-0 rounded-2xl border border-white/25 bg-white/10 p-3.5 sm:p-4">
                    <dt className="text-xs font-semibold text-teal-50">Total rated points</dt>
                    <dd className="mt-2 wrap-anywhere text-2xl font-bold tracking-tight tabular-nums sm:text-3xl">
                      {visibleSummary.scores.total_score?.toFixed(2) ?? "N/A"}
                    </dd>
                  </div>
                </dl>
              ) : (
                <p className="rounded-2xl border border-white/25 bg-white/10 px-4 py-3 text-sm leading-6 text-teal-50">
                  Score details are not available for this submission.
                </p>
              )
            )}
          </div>
        </section>

        {loading && (
          <div role="status" className="rounded-2xl border border-slate-200 bg-white p-5 text-sm text-slate-600 sm:p-6">
            Loading your answers…
            <div aria-hidden="true" className="mt-4 h-2 w-2/3 animate-pulse rounded-full bg-teal-100 motion-reduce:animate-none" />
          </div>
        )}

        {!loading && error && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
            {error}
          </p>
        )}

        {!loading && visibleSummary && modules.length === 0 && (
          <p className="rounded-xl border border-slate-200 bg-white px-5 py-6 text-sm text-slate-600">
            No saved answers were found for this evaluation.
          </p>
        )}

        {!loading && currentModule && (
          <section aria-labelledby="summary-module-title" className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-lg shadow-slate-900/5">
            <header className="border-b border-slate-200 bg-white px-4 py-5 sm:px-7 sm:py-6">
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <p className="rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800">Page {moduleIndex + 1} of {modules.length}</p>
                <div aria-hidden="true" className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-teal-600" style={{ width: `${(moduleIndex + 1) / modules.length * 100}%` }} />
                </div>
              </div>
              <h2 id="summary-module-title" ref={moduleHeading} tabIndex={-1} className="mt-3 scroll-mt-6 text-xl font-bold tracking-tight text-[#1F3A5F] sm:text-2xl">
                {currentModule.id === "other" ? currentModule.title : `Module ${currentModule.id} — ${currentModule.title}`}
              </h2>
              {modules.length > 1 && (
                <nav aria-label="Jump to a module" className="mt-4 inline-flex flex-wrap gap-1.5 rounded-2xl bg-slate-100 p-1.5">
                  {modules.map((module, index) => (
                    <button
                      key={module.id}
                      type="button"
                      aria-current={index === moduleIndex ? "page" : undefined}
                      aria-label={module.id === "other" ? module.title : `Module ${module.id} — ${module.title}`}
                      onClick={() => goToModule(index)}
                      className={`min-h-11 min-w-11 rounded-xl px-3 py-2 text-sm font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 ${index === moduleIndex
                        ? "bg-teal-800 text-white shadow-sm"
                        : "text-slate-700 hover:bg-white hover:text-teal-800"}`}
                    >
                      {module.id === "other" ? "Additional sections" : module.id}
                    </button>
                  ))}
                </nav>
              )}
            </header>
            <div className="space-y-4 bg-slate-50/80 p-3 sm:p-5">
              {currentModule.sections.map(section => {
                const score = scoresBySection.get(section.id);
                return (
                  <section key={section.id} aria-labelledby={`submitted-section-${section.id}`} className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
                    <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-4 sm:px-5">
                      <h3 id={`submitted-section-${section.id}`} className="font-semibold tracking-tight text-[#1F3A5F]">{section.title}</h3>
                      {score !== undefined && (
                        <p className="rounded-full bg-teal-50 px-3 py-1 text-sm font-semibold text-teal-900">
                          Section score {score.toFixed(2)}
                        </p>
                      )}
                    </header>
                    {section.answers.length === 0 && (
                      <p className="px-4 py-4 text-sm text-slate-600 sm:px-5">No saved answers for this section.</p>
                    )}
                    <div className="divide-y divide-slate-100 px-4 sm:px-5">
                      {section.answers.map(answer => (
                        <article key={answer.question_id} className={`py-4 ${typeof answer.answer === "number" || answer.answer === "N/A"
                          ? "flex flex-wrap items-start justify-between gap-2 sm:gap-4"
                          : ""}`}>
                          <h4 className="min-w-0 flex-1 wrap-anywhere text-sm font-medium leading-6 text-slate-800">{answer.question}</h4>
                          {Array.isArray(answer.answer) ? (
                            <ul className="mt-2 flex flex-wrap gap-2">
                              {answer.answer.map((value, index) => (
                                <li key={`${answer.question_id}-${index}`} className="rounded-full bg-teal-50 px-3 py-1 text-sm text-teal-900">
                                  {value}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className={typeof answer.answer === "number"
                              ? "shrink-0 rounded-lg bg-teal-50 px-3 py-1 text-sm font-bold tabular-nums text-teal-900"
                              : answer.answer === "N/A"
                                ? "shrink-0 rounded-lg bg-slate-100 px-3 py-1 text-sm font-semibold text-slate-600"
                                : "mt-2 whitespace-pre-wrap wrap-anywhere rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-sm leading-6 text-slate-800"}>
                              {String(answer.answer)}
                            </p>
                          )}
                        </article>
                      ))}
                    </div>
                  </section>
                );
              })}
            </div>
            {modules.length > 1 && (
              <nav aria-label="Submitted answer pages" className="grid grid-cols-2 gap-2 border-t border-slate-200 bg-white px-3 py-4 sm:flex sm:justify-between sm:gap-3 sm:px-6">
                <button
                  type="button"
                  disabled={moduleIndex === 0}
                  onClick={() => goToModule(moduleIndex - 1)}
                  className="min-h-11 rounded-xl border border-slate-300 px-2 py-2.5 text-sm font-semibold text-slate-700 hover:border-teal-600 hover:text-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50 sm:px-4"
                >
                  Previous module
                </button>
                <button
                  type="button"
                  disabled={moduleIndex + 1 >= modules.length}
                  onClick={() => goToModule(moduleIndex + 1)}
                  className="min-h-11 rounded-xl bg-teal-700 px-2 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50 sm:px-4"
                >
                  Next module
                </button>
              </nav>
            )}
          </section>
        )}
        <div className="flex justify-center sm:justify-end">
          <Link href="/evaluation/" className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-[#1F3A5F] shadow-sm transition hover:border-teal-400 hover:text-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700">
            <span aria-hidden="true">←</span>
            Back to My Evaluations
          </Link>
        </div>
      </main>
    </div>
  );
}

export default function EvaluationSummaryPage() {
  return (
    <Suspense fallback={<p className="p-8 text-center text-slate-500">Loading your submission…</p>}>
      <EvaluationSummaryContent />
    </Suspense>
  );
}
