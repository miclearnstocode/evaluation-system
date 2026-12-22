"use client";

import { evaluationDraftKey } from "../evaluation-draft";

import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiFetch, apiUrl, ApiRequestError } from "../../lib/api";
import { queueDiagnostic } from "../../lib/issue-diagnostics";
import EvaluatorHeader from "../evaluator-header";
import QuestionTranslationTooltip from "../../components/question-translation-tooltip";
import { useWalkthroughAction } from "../../components/walkthrough";
import { groupEvaluationSections, type EvaluationModule as GroupedModule } from "../evaluation-modules";

type Option = {
  id: number;
  label: string;
};

type Question = {
  id: number;
  type: "scale" | "rating" | "single_choice" | "multi_choice" | "yes_no" | "text";
  question_text: string;
  translation?: string | null;
  required: boolean;
  scale_min: number | null;
  scale_max: number | null;
  min_label: string | null;
  max_label: string | null;
  options: Option[];
};

type Section = {
  id: number;
  title: string;
  translation?: string | null;
  questions: Question[];
};

type EvaluationModule = GroupedModule<Section>;
type ScreeningModuleId = Extract<EvaluationModule, { screening: string }>["id"];

const POSITION_LABELS = new Map([
  ["student_leader", "Student Leader"],
  ["teaching_faculty", "Teaching Faculty"],
  ["non_teaching_staff", "Non-Teaching Staff"],
  ["campus_administrator_satellite_director", "Campus Administrator / Satellite Director"],
  ["director", "Director"],
  ["vice_president", "Vice President"],
]);

function moduleApplicability(moduleId: EvaluationModule["id"] | undefined, positionRole?: string | null) {
  switch (moduleId) {
    case "A":
    case "D":
      return {
        label: "Generally applicable",
        guidance: "Base your answers on firsthand experience with the Head of Office.",
        style: "border-teal-100 bg-teal-50 text-teal-950",
      };
    case "B":
      return {
        label: "Direct observation needed",
        guidance: "Answer the transformational and participative leadership ratings based on practices you directly observed.",
        style: "border-amber-200 bg-amber-50 text-amber-950",
      };
    case "C":
      return positionRole === "student_leader"
        ? {
            label: "Generally limited applicability",
            guidance: "Student Leaders should answer this module only if they directly participated in or observed the office’s internal operations.",
            style: "border-slate-200 bg-slate-100 text-slate-800",
          }
        : {
            label: "Direct observation needed",
            guidance: "Answer this module if you directly participated in or observed the office’s internal operations.",
            style: "border-amber-200 bg-amber-50 text-amber-950",
          };
  }
}

function isRating(question: Question) {
  return question.type === "scale" || question.type === "rating";
}

function requiresAnswer(question: Question) {
  return question.type !== "text" || question.required;
}

type EvaluationFormData = {
  evaluator_id: number;
  cycle_id: number;
  target_id: number;
  target_name: string;
  position_role?: string | null;
  office_head_name?: string | null;
  survey_title: string;
  description: string | null;
  sections: Section[];
};

type Answer = string | number | boolean | number[];
type PendingSubmission = { request_id: string; draftKey: string };

function pendingSubmissionKey(cycleId: string | number, targetId: string | number) {
  return `capsu:pending-evaluation:${cycleId}:${targetId}`;
}

function getSubmissionReceipt(cycleId: string | number, targetId: string | number, requestId: string) {
  return apiFetch<unknown>("/api/evaluator/submission-receipt", {
    method: "POST",
    signal: AbortSignal.timeout(7000),
    body: JSON.stringify({ cycle_id: Number(cycleId), target_id: Number(targetId), request_id: requestId }),
  });
}

function isConfirmedSubmission(result: unknown) {
  return typeof result === "object" && result !== null && "status" in result && result.status === "submitted";
}

const SUBMISSION_UNCONFIRMED_MESSAGE =
  "We couldn't confirm whether your evaluation was received. Your answers are still on this page. Reconnect, then retry safely; the same request ID will be reused to prevent a duplicate submission.";

class SubmissionUnconfirmedError extends Error {
  constructor() {
    super(SUBMISSION_UNCONFIRMED_MESSAGE);
  }
}

function isRetryableReceiptError(error: unknown) {
  if (error instanceof ApiRequestError) {
    return error.status === 404 || error.status === 408 || error.status >= 500;
  }
  return error instanceof TypeError || (error instanceof DOMException && error.name === "TimeoutError");
}

async function confirmSubmission(cycleId: string | number, targetId: string | number, requestId: string) {
  let lastError: unknown = null;
  for (const delay of [0, 1000, 2000]) {
    if (delay) await new Promise<void>((resolve) => window.setTimeout(resolve, delay));
    try {
      const receipt = await getSubmissionReceipt(cycleId, targetId, requestId);
      if (isConfirmedSubmission(receipt)) return receipt;
      lastError = null;
    } catch (error) {
      lastError = error;
      if (error instanceof ApiRequestError && error.status >= 400 && error.status < 500 && error.status !== 404) break;
      if (!isRetryableReceiptError(error)) throw error;
    }
  }

  const diagnosticsUrl = apiUrl("/api/issue-reports/diagnostics");
  if (lastError instanceof ApiRequestError && [401, 403].includes(lastError.status)) {
    queueDiagnostic(diagnosticsUrl, "submission_confirmation", "confirmation_unauthorized");
  } else if (lastError instanceof ApiRequestError && lastError.status >= 400 && lastError.status < 500 && lastError.status !== 404) {
    queueDiagnostic(diagnosticsUrl, "submission_confirmation", "confirmation_rejected");
  } else if (!lastError || (lastError instanceof ApiRequestError && lastError.status === 404)) {
    queueDiagnostic(diagnosticsUrl, "submission_confirmation", "receipt_missing");
  }
  throw new SubmissionUnconfirmedError();
}

type EvaluationDraft = {
  answers: Record<number, Answer>;
  screening: Partial<Record<ScreeningModuleId, boolean>>;
  moduleId?: EvaluationModule["id"];
};

function validDraftAnswer(question: Question, answer: unknown): answer is Answer {
  switch (question.type) {
    case "scale":
    case "rating":
      return answer === "N/A" || (
        typeof answer === "number" && Number.isInteger(answer) && answer !== 0 &&
        answer >= (question.scale_min ?? 1) && answer <= (question.scale_max ?? 5)
      );
    case "single_choice":
      return question.options.some(option => option.id === answer);
    case "multi_choice":
      return Array.isArray(answer) && new Set(answer).size === answer.length &&
        answer.every(id => question.options.some(option => option.id === id));
    case "yes_no":
      return typeof answer === "boolean";
    case "text":
      return typeof answer === "string" && !validateCommentText(answer);
  }
}

type SubmissionResult = {
  total_score: number | null;
  mean_score: number | null;
  section_scores: { section_id: number; title: string; score: number }[];
  question_scores: Record<string, number | null>;
};

const FOCUS_RING = "peer-focus-visible:ring-4 peer-focus-visible:ring-teal-600/25";
const COMMENT_TEXT = /^[A-Za-z0-9 \r\n.,!?'"()\-’]*$/;
const CODE_LIKE_TEXT =
  /\b(?:console|document|window|alert|prompt|print|eval)\s*\(|\b(?:function|const|let|var|def|class|import|export)\s+[A-Za-z_]\w*\s*(?:=|\(|\{)|\b(?:select|insert|update|delete|drop|alter|truncate)\s+(?:\*|from|into|table|set)\b/i;
const TEXT_VALIDATION_MESSAGE =
  "Use unaccented letters, numbers, spaces, and basic punctuation. Code and markup are not allowed.";

function validateCommentText(value: string) {
  return value.length > 5000 || !COMMENT_TEXT.test(value) || CODE_LIKE_TEXT.test(value)
    ? TEXT_VALIDATION_MESSAGE
    : "";
}

function isScore(value: unknown): value is number | null {
  return value === null || (typeof value === "number" && Number.isFinite(value));
}

function isSubmissionResult(value: unknown): value is SubmissionResult {
  if (typeof value !== "object" || value === null) return false;
  const result = value as Record<string, unknown>;
  if (
    !isScore(result.total_score) ||
    !isScore(result.mean_score) ||
    !Array.isArray(result.section_scores) ||
    typeof result.question_scores !== "object" ||
    result.question_scores === null
  ) {
    return false;
  }
  return (
    result.section_scores.every(
      (section) =>
        typeof section === "object" &&
        section !== null &&
        "section_id" in section &&
        typeof section.section_id === "number" &&
        "title" in section &&
        typeof section.title === "string" &&
        "score" in section &&
        typeof section.score === "number" &&
        Number.isFinite(section.score),
    ) &&
    Object.values(result.question_scores).every(
      (score) => score === null || (typeof score === "number" && Number.isFinite(score)),
    )
  );
}

function isAnswered(answer: Answer | undefined) {
  if (answer === undefined || answer === null) return false;
  if (typeof answer === "string") return answer.trim().length > 0;
  if (Array.isArray(answer)) return answer.length > 0;
  return true;
}

function CheckIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

export default function EvaluationForm({
  cycleId,
  targetId,
}: {
  cycleId: string;
  targetId: string;
}) {
  const advanceWalkthrough = useWalkthroughAction();
  const [form, setForm] = useState<EvaluationFormData | null>(null);
  const [answers, setAnswers] = useState<Record<number, Answer>>({});
  const [rejectedTextPastes, setRejectedTextPastes] = useState<Record<number, boolean>>({});
  const [moduleIndex, setModuleIndex] = useState(0);
  const [screening, setScreening] = useState<Partial<Record<ScreeningModuleId, boolean>>>({});
  const moduleHeading = useRef<HTMLHeadingElement>(null);
  const [submitted, setSubmitted] = useState(false);
  const [submissionResult, setSubmissionResult] = useState<SubmissionResult | null>(null);
  const [error, setError] = useState(
    cycleId && targetId ? "" : "Choose an evaluation from My Evaluations first.",
  );
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [loading, setLoading] = useState(Boolean(cycleId && targetId));
  const [submitting, setSubmitting] = useState(false);
  const [submissionUnconfirmed, setSubmissionUnconfirmed] = useState(false);
  const [invalidQuestionId, setInvalidQuestionId] = useState<number>();
  const [draftKey, setDraftKey] = useState("");
  const pendingRequest = useRef<PendingSubmission | null>(null);
  const [draftStatus, setDraftStatus] = useState("");
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const updateConnection = () => setOffline(!navigator.onLine);
    updateConnection();
    window.addEventListener("online", updateConnection);
    window.addEventListener("offline", updateConnection);
    return () => {
      window.removeEventListener("online", updateConnection);
      window.removeEventListener("offline", updateConnection);
    };
  }, []);

  useEffect(() => {
    if (!cycleId || !targetId) {
      return;
    }

    const controller = new AbortController();
    pendingRequest.current = null;
    apiFetch<EvaluationFormData>(
      `/api/evaluator/targets/${encodeURIComponent(targetId)}/form?cycle_id=${encodeURIComponent(cycleId)}`,
      { signal: controller.signal },
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setForm(data);
        if (!Number.isInteger(data.evaluator_id)) {
          setDraftStatus("Draft saving is unavailable.");
          return;
        }
        const key = evaluationDraftKey(data.evaluator_id, data.cycle_id, data.target_id);
        setDraftKey(key);
        try {
          const saved = window.localStorage.getItem(key);
          if (!saved) return;
          const draft = JSON.parse(saved) as Partial<EvaluationDraft> | null;
          if (!draft || typeof draft !== "object") return;
          const availableModules = groupEvaluationSections(data.sections);
          const restoredAnswers: EvaluationDraft["answers"] = {};
          const restoredScreening: EvaluationDraft["screening"] = {};
          for (const draftModule of availableModules) {
            if ("screening" in draftModule) {
              const decision = draft.screening?.[draftModule.id];
              if (typeof decision === "boolean") restoredScreening[draftModule.id] = decision;
            }
            for (const section of draftModule.sections) {
              for (const question of section.questions) {
                const answer = draft.answers?.[question.id];
                if (validDraftAnswer(question, answer)) restoredAnswers[question.id] = answer;
              }
            }
          }
          setAnswers(restoredAnswers);
          setScreening(restoredScreening);
          setModuleIndex(Math.max(0, availableModules.findIndex(module => module.id === draft.moduleId)));
          setDraftStatus("Draft restored from this browser.");
        } catch {
          setDraftStatus("The saved draft could not be restored.");
        }
      })
      .catch(async (requestError: Error) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiRequestError && requestError.status === 409) {
          try {
            const key = pendingSubmissionKey(cycleId, targetId);
            const pending: PendingSubmission | null = JSON.parse(window.localStorage.getItem(key) ?? "null");
            if (pending?.request_id) {
              const receipt = await getSubmissionReceipt(cycleId, targetId, pending.request_id);
              if (controller.signal.aborted) return;
              if (isConfirmedSubmission(receipt)) {
                setSubmissionResult(isSubmissionResult(receipt) ? receipt : null);
                setSubmitted(true);
                window.localStorage.removeItem(pending.draftKey);
                window.localStorage.removeItem(key);
                return;
              }
            }
          } catch {
            // Retain the local draft until a receipt is confirmed.
          }
        }
        if (!controller.signal.aborted) setError(requestError.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [cycleId, targetId, loadAttempt]);

  function saveDraft(changes: Partial<EvaluationDraft>) {
    if (!draftKey) return;
    try {
      window.localStorage.setItem(draftKey, JSON.stringify({
        answers, screening, moduleId: currentModule?.id, ...changes,
      }));
      setDraftStatus("Draft saved on this device");
    } catch {
      setDraftStatus("Draft could not be saved on this browser.");
    }
  }

  function setAnswer(questionId: number, value: Answer) {
    const nextAnswers = { ...answers, [questionId]: value };
    setAnswers(nextAnswers);
    saveDraft({ answers: nextAnswers });
    if (questionId === invalidQuestionId) {
      setInvalidQuestionId(undefined);
      setError("");
    }
  }

  function toggleOption(questionId: number, optionId: number) {
    const current = answers[questionId];
    const selected = Array.isArray(current) ? current : [];
    setAnswer(
      questionId,
      selected.includes(optionId)
        ? selected.filter((id) => id !== optionId)
        : [...selected, optionId],
    );
  }

  const modules = groupEvaluationSections(form?.sections ?? []);
  const currentModule = modules[moduleIndex];
  const positionLabel = form?.position_role ? POSITION_LABELS.get(form.position_role) : undefined;
  const applicability = moduleApplicability(currentModule?.id, form?.position_role);
  const hasNextModule = moduleIndex + 1 < modules.length;
  function screeningAnswer(module: EvaluationModule) {
    return "screening" in module ? screening[module.id] : true;
  }

  function moduleQuestions(module: EvaluationModule) {
    return module.sections.flatMap(section => section.questions);
  }

  function goToModule(index: number, message = "", questionId?: number) {
    setModuleIndex(index);
    if (index !== moduleIndex) saveDraft({ moduleId: modules[index]?.id });
    setInvalidQuestionId(questionId);
    setError(message);
    requestAnimationFrame(() => {
      const heading =
        (questionId === undefined ? null : document.getElementById(`evaluation-question-${questionId}`)) ??
        moduleHeading.current;
      heading?.focus({ preventScroll: true });
      heading?.scrollIntoView({ block: "start" });
    });
  }

  function moduleError(module: EvaluationModule): { message: string; questionId?: number } | null {
    const decision = screeningAnswer(module);
    const questions = moduleQuestions(module);
    if (decision === undefined) return { message: "Choose Yes or No to continue." };
    if (decision === false) {
      return questions.some(question => question.required && !isRating(question))
        ? { message: "This module has a required question that cannot be skipped. Contact the survey administrator." }
        : null;
    }

    for (const question of questions) {
      const answer = answers[question.id];
      if (requiresAnswer(question) && !isAnswered(answer)) {
        return {
          message: isRating(question)
            ? "Choose a rating or Unable to assess (N/A) for this question."
            : "Answer this required question to continue.",
          questionId: question.id,
        };
      }
      if (question.type === "text" && typeof answer === "string" && validateCommentText(answer)) {
        return { message: TEXT_VALIDATION_MESSAGE, questionId: question.id };
      }
    }
    return null;
  }

  async function advanceOrSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form || submitting) return;

    if (hasNextModule && currentModule) {
      const issue = moduleError(currentModule);
      goToModule(issue ? moduleIndex : moduleIndex + 1, issue?.message, issue?.questionId);
      return;
    }

    for (const [index, module] of modules.entries()) {
      const issue = moduleError(module);
      if (issue) {
        goToModule(index, issue.message, issue.questionId);
        return;
      }
    }

    if (!navigator.onLine) return;

    const submittedAnswers = Object.fromEntries(
      modules.flatMap(module => {
        const questions = moduleQuestions(module);
        if (screeningAnswer(module) === false) {
          return questions.filter(isRating).map(question => [question.id, "N/A"]);
        }
        return questions.filter(question => isAnswered(answers[question.id]))
          .map(question => [question.id, answers[question.id]]);
      }),
    );
    setError("");
    setSubmissionUnconfirmed(false);
    setSubmitting(true);
    try {
      const key = pendingSubmissionKey(form.cycle_id, form.target_id);
      let stored: PendingSubmission | null = null;
      try {
        stored = JSON.parse(window.localStorage.getItem(key) ?? "null");
      } catch {
        // Keep the request ID in memory if browser storage is unavailable.
      }
      const matchingStored = draftKey && stored?.draftKey === draftKey ? stored : null;
      const pending = pendingRequest.current ?? matchingStored ?? { request_id: crypto.randomUUID(), draftKey };
      pendingRequest.current = pending;
      try {
        window.localStorage.setItem(key, JSON.stringify(pending));
      } catch {
        // The current form can still retry with its in-memory request ID.
      }

      let result: unknown;
      try {
        result = await apiFetch<unknown>("/api/evaluator/submit", {
          method: "POST",
          signal: AbortSignal.timeout(30000),
          body: JSON.stringify({
            cycle_id: form.cycle_id,
            target_id: form.target_id,
            answers: submittedAnswers,
            request_id: pending.request_id,
          }),
        });
        if (!isConfirmedSubmission(result)) throw new Error("Missing submission receipt.");
      } catch (problem) {
        if (problem instanceof ApiRequestError && ![408, 409, 502, 503, 504].includes(problem.status)) throw problem;
        try {
          result = await confirmSubmission(form.cycle_id, form.target_id, pending.request_id);
        } catch (confirmationError) {
          if (!(confirmationError instanceof SubmissionUnconfirmedError)) throw confirmationError;
          if (problem instanceof ApiRequestError && problem.status === 409) throw problem;
          setSubmissionUnconfirmed(true);
          throw confirmationError;
        }
      }
      pendingRequest.current = null;
      setSubmissionUnconfirmed(false);
      try {
        window.localStorage.removeItem(key);
      } catch {
        // A browser storage failure does not change the server's receipt.
      }
      setSubmissionResult(isSubmissionResult(result) ? result : null);
      setSubmitted(true);
      if (draftKey) {
        try {
          window.localStorage.removeItem(draftKey);
        } catch {
          // A browser storage failure does not change the server's submission result.
        }
      }
      advanceWalkthrough?.("submit-evaluation");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The evaluation could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  }

  const allQuestions = modules.filter(module => screeningAnswer(module) !== false).flatMap(moduleQuestions);
  const totalQuestions = allQuestions.length;
  const answeredQuestions = allQuestions.filter((question) => isAnswered(answers[question.id])).length;
  const progress = totalQuestions === 0 ? 0 : Math.round((answeredQuestions / totalQuestions) * 100);

  function renderQuestion(question: Question) {
    const current = answers[question.id];
    const required = requiresAnswer(question);
    const textValue = typeof current === "string" ? current : "";
    const textValidationMessage =
      validateCommentText(textValue) ||
      (rejectedTextPastes[question.id] ? TEXT_VALIDATION_MESSAGE : "");
    const textValidationId = `question-${question.id}-text-validation`;
    const selectedOptions = Array.isArray(current) ? current : [];
    const optionRow = (isSelected: boolean) =>
      `group flex cursor-pointer items-center gap-3 rounded-xl border px-4 py-3.5 text-sm transition ${
        isSelected
          ? "border-teal-500 bg-teal-50/70 text-teal-950 shadow-sm shadow-teal-600/10"
          : "border-slate-200 bg-white text-slate-800 hover:border-slate-300 hover:bg-slate-50"
      }`;

    return (
      <div key={question.id} className="py-7 first:pt-0 last:pb-0">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <h4
            id={`evaluation-question-${question.id}`}
            tabIndex={-1}
            className="min-w-0 scroll-mt-24 wrap-anywhere text-[15px] font-semibold leading-6 text-slate-900"
          >
            {question.question_text}
            {required ? (
              <span className="ml-1 text-red-600" aria-label="required">*</span>
            ) : null}
            <QuestionTranslationTooltip translation={question.translation} />
          </h4>
          {isAnswered(current) && (
            <span className="mt-0.5 inline-flex shrink-0 items-center gap-1 rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-700 ring-1 ring-teal-600/20">
              <CheckIcon className="h-3 w-3" />
              Answered
            </span>
          )}
        </div>

        {invalidQuestionId === question.id && error && (
          <p id={`evaluation-question-${question.id}-error`} role="alert" className="mb-3 text-sm font-semibold text-red-700">
            {error}
          </p>
        )}

        {isRating(question) && (() => {
          const min = question.scale_min ?? 1;
          const max = question.scale_max ?? 5;
          const values = Array.from({ length: max - min + 1 }, (_, index) => min + index)
            .filter((value) => value !== 0);
          const scaleLabelsId = `scale-labels-${question.id}`;
          return (
            <div className="max-w-xl">
              <div
                className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,2.75rem),1fr))] gap-1.5 sm:gap-2"
                role="radiogroup"
                data-evaluation-rating
                aria-label={question.question_text}
                aria-describedby={invalidQuestionId === question.id
                  ? `${scaleLabelsId} evaluation-question-${question.id}-error`
                  : scaleLabelsId}
              >
                {[...values, "N/A"].map((value) => {
                  const isSelected = current === value;
                  return (
                    <label key={value} className="cursor-pointer">
                      <input
                        className="peer sr-only"
                        type="radio"
                        name={`question-${question.id}`}
                        value={value}
                        aria-label={value === "N/A" ? "Unable to assess (N/A)" : undefined}
                        checked={isSelected}
                        onChange={() => {
                          setAnswer(question.id, value);
                          advanceWalkthrough?.("choose-rating");
                        }}
                        required={required}
                      />
                      <span
                        className={`flex h-14 items-center justify-center rounded-xl border text-base font-semibold transition ${FOCUS_RING} ${
                          isSelected
                            ? "border-[#0047AB] bg-linear-to-b from-[#0047AB] to-capsu-banner-end text-white shadow-md shadow-teal-600/25"
                            : "border-slate-300 bg-white text-slate-700 hover:border-teal-500 hover:bg-teal-50"
                        }`}
                      >
                        {value}
                      </span>
                    </label>
                  );
                })}
              </div>
              <div id={scaleLabelsId} className="mt-2.5 grid grid-cols-2 gap-3 wrap-anywhere text-xs text-slate-600">
                <div>
                  <p className="font-semibold">{values[0]} — Lowest rating</p>
                  {question.min_label && <p>{question.min_label}</p>}
                </div>
                <div className="text-right">
                  <p className="font-semibold">{values[values.length - 1]} — Highest rating</p>
                  {question.max_label && <p>{question.max_label}</p>}
                </div>
                <p className="col-span-2">Choose Unable to assess (N/A) when you cannot rate this item. It does not count toward your score.</p>
              </div>
            </div>
          );
        })()}

        {question.type === "single_choice" && (
          <div className="space-y-2.5">
            {question.options.map((option) => {
              const isSelected = current === option.id;
              return (
                <label key={option.id} className={optionRow(isSelected)}>
                  <input
                    type="radio"
                    name={`question-${question.id}`}
                    value={option.id}
                    checked={isSelected}
                    onChange={() => setAnswer(question.id, option.id)}
                    required={required}
                    className="sr-only"
                  />
                  <span
                    aria-hidden="true"
                    className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 transition ${
                      isSelected ? "border-[#0047AB] bg-[#0047AB] text-white" : "border-slate-300 bg-white group-hover:border-teal-400"
                    }`}
                  >
                    {isSelected && <span className="h-2 w-2 rounded-full bg-white" />}
                  </span>
                  <span className="min-w-0 flex-1 wrap-anywhere">{option.label}</span>
                </label>
              );
            })}
          </div>
        )}

        {question.type === "multi_choice" && (
          <div className="space-y-2.5" role="group" aria-label={question.question_text}>
            {question.options.map((option) => {
              const isSelected = selectedOptions.includes(option.id);
              return (
                <label key={option.id} className={optionRow(isSelected)}>
                  <input
                    type="checkbox"
                    checked={isSelected}
                    onChange={() => toggleOption(question.id, option.id)}
                    className="sr-only"
                  />
                  <span
                    aria-hidden="true"
                    className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border-2 transition ${
                      isSelected ? "border-[#0047AB] bg-[#0047AB] text-white" : "border-slate-300 bg-white group-hover:border-teal-400"
                    }`}
                  >
                    {isSelected && <CheckIcon className="h-3 w-3" />}
                  </span>
                  <span className="min-w-0 flex-1 wrap-anywhere">{option.label}</span>
                </label>
              );
            })}
          </div>
        )}

        {question.type === "yes_no" && (
          <div className="grid grid-cols-2 gap-2 sm:flex sm:gap-3" role="radiogroup" aria-label={question.question_text}>
            {[{ label: "Yes", value: true }, { label: "No", value: false }].map((choice) => {
              const isSelected = current === choice.value;
              return (
                <label key={choice.label} className="cursor-pointer min-w-0">
                  <input
                    className="peer sr-only"
                    type="radio"
                    name={`question-${question.id}`}
                    checked={isSelected}
                    onChange={() => setAnswer(question.id, choice.value)}
                    required={required}
                  />
                  <span
                    className={`flex min-h-11 items-center justify-center gap-1.5 rounded-xl border px-3 py-3 sm:min-w-28 sm:px-6 text-sm font-semibold transition ${FOCUS_RING} ${
                      isSelected
                        ? "border-[#0047AB] bg-linear-to-b from-[#0047AB] to-capsu-banner-end text-white shadow-md shadow-teal-600/25"
                        : "border-slate-300 bg-white text-slate-700 hover:border-teal-500 hover:bg-teal-50"
                    }`}
                  >
                    {isSelected && <CheckIcon className="h-4 w-4" />}
                    {choice.label}
                  </span>
                </label>
              );
            })}
          </div>
        )}

        {question.type === "text" && (
          <>
            <div className="mb-3 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs leading-5 text-amber-800">
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="mt-0.5 h-4 w-4 shrink-0">
                <path fillRule="evenodd" d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495ZM10 6a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0v-3.5A.75.75 0 0 1 10 6Zm0 9a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z" clipRule="evenodd" />
              </svg>
              <p>Do not include your name or details that could identify you. Comments are reviewed before they can be shown.</p>
            </div>
            <div>
              <div className="relative">
                <textarea
                  rows={4}
                  maxLength={5000}
                  value={textValue}
                  lang="en"
                  spellCheck
                  onChange={(event) => {
                    setAnswer(question.id, event.target.value);
                    if (!validateCommentText(event.target.value)) {
                      setRejectedTextPastes((previous) => ({
                        ...previous,
                        [question.id]: false,
                      }));
                    }
                  }}
                  onPaste={(event) => {
                    const pastedText = event.clipboardData.getData("text");
                    const target = event.currentTarget;
                    const start = target.selectionStart ?? target.value.length;
                    const end = target.selectionEnd ?? target.value.length;
                    const nextValue =
                      target.value.slice(0, start) + pastedText + target.value.slice(end);
                    if (validateCommentText(nextValue)) {
                      event.preventDefault();
                      setRejectedTextPastes((previous) => ({
                        ...previous,
                        [question.id]: true,
                      }));
                    }
                  }}
                  required={required}
                  aria-invalid={Boolean(textValidationMessage)}
                  aria-describedby={textValidationId}
                  placeholder="Share additional feedback…"
                  className={`w-full rounded-xl border bg-white px-4 pt-3 pb-8 text-base text-slate-800 outline-none sm:text-sm transition focus:ring-4 ${
                    textValidationMessage
                      ? "border-red-400 focus:border-red-500 focus:ring-red-500/10"
                      : "border-slate-300 focus:border-teal-600 focus:ring-teal-600/10"
                  }`}
                />
                <span className="pointer-events-none absolute bottom-2.5 right-3 rounded-md bg-white/90 px-1.5 py-0.5 text-xs font-medium text-slate-400">
                  {textValue.length.toLocaleString()} / 5,000
                </span>
              </div>
              <p
                id={textValidationId}
                aria-live="polite"
                className={`mt-1.5 text-xs ${
                  textValidationMessage ? "font-medium text-red-700" : "text-slate-500"
                }`}
              >
                {textValidationMessage || "You may write in English, Filipino, or your local dialect."}
              </p>
            </div>
          </>
        )}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-50 via-white to-teal-50/40 text-slate-900">
      <EvaluatorHeader currentPage="form" />
      <main className="mx-auto max-w-3xl space-y-5 px-3 py-5 sm:space-y-6 sm:px-5 sm:py-10">
        {loading ? (
          <div role="status" aria-label="Loading evaluation" className="animate-pulse space-y-4">
            <div className="h-44 rounded-3xl border border-slate-200 bg-white shadow-sm" />
            <div className="h-72 rounded-3xl border border-slate-200 bg-white shadow-sm" />
            <span className="sr-only">Loading evaluation…</span>
          </div>
        ) : error && !form ? (
          <div className="rounded-2xl border border-red-200 bg-white p-6 shadow-sm">
            <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <p>{error}</p>
            </div>
            <div className="mt-3"><button type="button" className="text-sm font-semibold text-capsu-blue underline"
                onClick={() => { setError(""); setLoading(true); setLoadAttempt((attempt) => attempt + 1); }}>
                Try again
              </button></div>
            <Link
              href="/evaluation"
              className="mt-4 inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:border-slate-300 hover:text-teal-800"
            >
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden="true">
                <line x1="19" y1="12" x2="5" y2="12" />
                <polyline points="12 19 5 12 12 5" />
              </svg>
              Return to My Evaluations
            </Link>
          </div>
        ) : submitted ? (
          <section className="space-y-6 rounded-3xl border border-slate-200 bg-white p-6 shadow-lg shadow-slate-200/50 sm:p-8">
            <div className="text-center">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-teal-50 text-2xl font-bold text-teal-800" aria-hidden="true">
                ✓
              </div>
              <h1 id="evaluation-submitted-title" className="mt-4 text-2xl font-bold tracking-tight text-[#0C356A]">
                Evaluation submitted
              </h1>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Thank you for your feedback. Your evaluation has been recorded.
              </p>
            </div>

            {submissionResult ? (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-2xl bg-teal-50 p-5 text-center">
                    <p className="text-sm font-medium text-teal-900">Performance score</p>
                    <p className="mt-2 text-3xl font-bold text-teal-950">
                      {submissionResult.mean_score?.toFixed(2) ?? "N/A"}
                    </p>
                  </div>
                  <div className="rounded-2xl bg-slate-50 p-5 text-center">
                    <p className="text-sm font-medium text-slate-700">Total rated points</p>
                    <p className="mt-2 text-3xl font-bold text-slate-900">
                      {submissionResult.total_score?.toFixed(2) ?? "N/A"}
                    </p>
                  </div>
                </div>

                {modules.filter(module => screeningAnswer(module) !== false).flatMap(module => module.sections).map((section) => {
                  const sectionScore = submissionResult.section_scores.find(
                    (score) => score.section_id === section.id,
                  );
                  return (
                    <section key={section.id} className="overflow-hidden rounded-2xl border border-slate-200">
                      <header className="flex items-center justify-between gap-4 bg-slate-50 px-5 py-3">
                        <h2 className="font-semibold text-[#0C356A]">{section.title}</h2>
                        <span className="text-sm font-semibold text-slate-700">
                          Section score: {sectionScore?.score.toFixed(2) ?? "N/A"}
                        </span>
                      </header>
                      <ul className="divide-y divide-slate-100 px-5">
                        {section.questions.map((question) => {
                          const score = submissionResult.question_scores[String(question.id)];
                          const scoreLabel =
                            question.type === "text"
                              ? "Not scored"
                              : answers[question.id] === "N/A"
                                ? "N/A"
                                : typeof score === "number"
                                  ? `${score.toFixed(2)} points`
                                  : isAnswered(answers[question.id]) ? "Not scored" : "Not answered";
                          return (
                            <li key={question.id} className="flex items-start justify-between gap-4 py-3 text-sm">
                              <span className="text-slate-700">{question.question_text}</span>
                              <span className="shrink-0 font-semibold text-slate-900">{scoreLabel}</span>
                            </li>
                          );
                        })}
                      </ul>
                    </section>
                  );
                })}
              </>
            ) : (
              <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                Your evaluation was recorded successfully. The detailed score receipt is unavailable.
              </p>
            )}

            <Link
              href="/evaluation"
              className="inline-flex w-full justify-center rounded-lg bg-[#0047AB] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#0C356A]"
            >
              Back to My Evaluations
            </Link>
          </section>
        ) : form ? (
          <>
            <Link
              href="/evaluation"
              onClick={() => saveDraft({})}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-600 shadow-sm transition hover:border-slate-300 hover:text-teal-800"
            >
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden="true">
                <line x1="19" y1="12" x2="5" y2="12" />
                <polyline points="12 19 5 12 12 5" />
              </svg>
              Back to My Evaluations
            </Link>

            {/* Hero */}
            <section className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-lg shadow-slate-200/50">
              <div className="relative overflow-hidden bg-linear-to-br from-capsu-banner-start via-capsu-banner-middle to-capsu-banner-end px-4 py-5 text-white sm:px-8 sm:py-8">
                <div className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full bg-white/10 blur-2xl" aria-hidden="true" />
                <div className="pointer-events-none absolute -bottom-20 -left-16 h-56 w-56 rounded-full bg-teal-300/20 blur-3xl" aria-hidden="true" />
                <div className="relative">
                  <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-[0.14em] text-teal-100 ring-1 ring-white/20">
                    <span className="h-1.5 w-1.5 rounded-full bg-teal-300" aria-hidden="true" />
                    {form.survey_title}
                  </span>
                  <h1 className="mt-3 wrap-anywhere text-2xl font-bold tracking-tight sm:text-3xl">{form.target_name}</h1>
                  {form.office_head_name && (
                    <p className="mt-2 text-sm text-teal-50/90">
                      <span className="text-teal-200/80">Office head:</span>{" "}
                      <span className="font-medium text-white">{form.office_head_name}</span>
                    </p>
                  )}
                </div>
              </div>
              <div className="p-4 sm:p-8">
                {form.description && (
                  <p className="text-sm leading-6 text-slate-600">{form.description}</p>
                )}
                <div className="mt-5 flex items-start gap-3 rounded-2xl border border-teal-200 bg-linear-to-r from-teal-50 to-white px-4 py-3.5">
                  <span aria-hidden="true" className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-teal-700 ring-1 ring-teal-600/20">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
                      <circle cx="12" cy="12" r="10" />
                      <line x1="12" y1="16" x2="12" y2="12" />
                      <line x1="12" y1="8" x2="12.01" y2="8" />
                    </svg>
                  </span>
                  <p className="text-sm leading-6 text-teal-950">
                    Your name, email address, and account ID are hidden in the Admin submission review.
                  </p>
                </div>
              </div>
            </section>

            {/* Sticky progress */}
            <div className="sticky top-2 z-10 rounded-2xl border border-slate-200 bg-white/95 px-4 py-3 shadow-sm backdrop-blur-md sm:px-5">
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5">
                  <span className="text-sm font-semibold text-[#0C356A]">Evaluation progress</span>
                  <span className="text-xs text-slate-600">
                    <span className="font-semibold tabular-nums">{answeredQuestions} of {totalQuestions}</span> answered
                  </span>
                </div>
                <span className="shrink-0 rounded-full bg-teal-50 px-2.5 py-1 text-sm font-bold tabular-nums text-teal-800">
                  {progress}%
                </span>
              </div>
              <div
                className="mt-2.5 h-2 overflow-hidden rounded-full bg-slate-200"
                role="progressbar"
                aria-label="Evaluation progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                aria-valuetext={`${answeredQuestions} of ${totalQuestions} questions answered, ${progress}%`}
              >
                <div
                  className="h-full rounded-full bg-linear-to-r from-teal-700 to-teal-500 motion-safe:transition-[width] motion-safe:duration-300"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>

            <p role="status" className="text-xs text-slate-600">
              {draftStatus || "Answers are saved on this device as you go."}
            </p>

            {offline && (
              <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                You’re offline. You can keep answering and moving between modules. Reconnect to submit.
              </p>
            )}

            <form onSubmit={advanceOrSubmit} noValidate className="space-y-6">
              {currentModule && (
                <section key={currentModule.id} className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm" aria-labelledby="current-module-title">
                  <header className="border-b border-slate-100 bg-slate-50 px-4 py-4 sm:px-8">
                    <p className="text-xs font-semibold text-slate-600">
                      Step {moduleIndex + 1} of {modules.length}
                    </p>
                    <h2 id="current-module-title" ref={moduleHeading} tabIndex={-1} className="mt-1 scroll-mt-24 text-xl font-semibold text-[#0C356A]">
                      {currentModule.id !== "other" && `Module ${currentModule.id} — `}
                      {currentModule.title}
                    </h2>
                    {applicability && (
                      <div className={`mt-3 rounded-xl border px-3 py-2.5 text-sm ${applicability.style}`}>
                        <p className="font-semibold">
                          {applicability.label}
                          {positionLabel && <span className="font-normal"> · {positionLabel}</span>}
                        </p>
                        <p id="module-applicability" className="mt-1 text-sm leading-5">{applicability.guidance}</p>
                      </div>
                    )}
                  </header>

                  {"screening" in currentModule && (
                    <fieldset data-evaluation-screening aria-describedby="module-applicability" className="border-b border-teal-100 bg-teal-50/60 px-4 pb-4 sm:px-8">
                      <legend className="float-start w-full pt-4 text-sm font-semibold text-teal-950">
                        {currentModule.screening}
                      </legend>
                      <div className="clear-both flex flex-wrap gap-3 pt-3">
                        {[{ value: true, label: "Yes" }, { value: false, label: "No" }].map(choice => (
                          <label key={choice.label} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-teal-200 bg-white px-4 py-2 text-sm font-semibold text-teal-950">
                            <input
                              type="radio"
                              name={`screening-${currentModule.id}`}
                              checked={screening[currentModule.id] === choice.value}
                              onChange={() => {
                                const nextScreening = { ...screening, [currentModule.id]: choice.value };
                                setScreening(nextScreening);
                                saveDraft({ screening: nextScreening });
                                setInvalidQuestionId(undefined);
                                setError("");
                              }}
                              disabled={submitting}
                              className="size-4 accent-teal-700"
                            />
                            {choice.label}
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  )}

                  {screeningAnswer(currentModule) === false && (
                    <p role="status" className="px-4 py-5 text-sm text-slate-600 sm:px-8">This module will be skipped.</p>
                  )}
                  {screeningAnswer(currentModule) === true && (
                    <div className="divide-y divide-slate-200">
                      {currentModule.sections.map(section => (
                        <section key={section.id} className="px-4 py-5 sm:px-8 sm:py-7" aria-labelledby={`evaluation-section-${section.id}`}>
                          <h3 id={`evaluation-section-${section.id}`} className="mb-5 text-base font-semibold text-[#0C356A]">
                            {section.title}
                            <QuestionTranslationTooltip translation={section.translation} />
                          </h3>
                          <div className="divide-y divide-slate-100">
                            {section.questions.map(renderQuestion)}
                          </div>
                        </section>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {error && invalidQuestionId === undefined && (
                <div role="alert" className={`flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${submissionUnconfirmed ? "border-amber-200 bg-amber-50 text-amber-900" : "border-red-200 bg-red-50 text-red-700"}`}>
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="12" y1="8" x2="12" y2="12" />
                    <line x1="12" y1="16" x2="12.01" y2="16" />
                  </svg>
                  <p>{error}</p>
                </div>
              )}

              <nav aria-label="Evaluation modules" className="rounded-3xl border border-slate-200 bg-white p-4 shadow-sm sm:px-8">
                <div className="grid gap-3 sm:flex sm:items-center sm:justify-between">
                  <button
                    type="button"
                    disabled={moduleIndex === 0 || submitting}
                    onClick={() => goToModule(moduleIndex - 1)}
                    className="rounded-xl border border-slate-300 px-5 py-3 text-sm font-semibold text-slate-700 transition hover:border-teal-600 hover:text-teal-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous module
                  </button>
                  <button
                    id="evaluation-form-action"
                    type="submit"
                    disabled={submitting || (offline && !hasNextModule)}
                    className="group inline-flex items-center justify-center gap-2 rounded-xl bg-linear-to-r from-[#0047AB] to-capsu-banner-end px-7 py-3.5 text-sm font-semibold text-white shadow-lg shadow-teal-600/20 transition hover:shadow-teal-600/30 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-teal-600/30 disabled:cursor-wait disabled:opacity-70 disabled:shadow-none"
                  >
                    {submitting ? (
                      <>
                        <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                        </svg>
                        Submitting…
                      </>
                    ) : (
                      <>
                        {hasNextModule ? "Next module" : submissionUnconfirmed ? "Retry submission safely" : "Submit evaluation"}
                        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden="true">
                          <line x1="5" y1="12" x2="19" y2="12" />
                          <polyline points="12 5 19 12 12 19" />
                        </svg>
                      </>
                    )}
                  </button>
                </div>
              </nav>
            </form>
          </>
        ) : null}
      </main>
    </div>
  );
}
