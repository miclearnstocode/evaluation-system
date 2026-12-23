"use client";

import AdminLoadingSkeleton from "../../components/admin-loading-skeleton";
import { useEffect, useState } from "react";
import ReviewPageHeader from "../../components/review-page-header";
import { apiFetch } from "../../lib/api";
import SearchableSelect from "../../components/searchable-select";

type Comment = { question: string; body: string };
type CommentAnalysis = {
  comment_count: number;
  sentiment: { label: string; count: number; percentage: number }[];
  themes: { name: string; keywords: string[]; comment_count: number }[];
};
type Options = {
  cycles: { id: number; name: string; status: "open" | "closed"; target_ids: number[] }[];
  targets: { id: number; name: string; office_head_name: string | null }[];
};

const selectClass = "mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";

function OfficeComments({ cycleId, office }: {
  cycleId: number;
  office: Options["targets"][number];
}) {
  const [comments, setComments] = useState<Comment[] | null>(null);
  const [error, setError] = useState("");
  const [limit, setLimit] = useState(25);
  const [analysis, setAnalysis] = useState<CommentAnalysis | null>(null);
  const [analysisError, setAnalysisError] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const groupedComments = comments?.slice(0, limit).reduce<
    { question: string; answers: { body: string; key: number }[] }[]
  >((groups, comment, index) => {
    let group = groups.find(item => item.question === comment.question);
    if (!group) {
      group = { question: comment.question, answers: [] };
      groups.push(group);
    }
    group.answers.push({ body: comment.body, key: index });
    return groups;
  }, []);

  useEffect(() => {
    let active = true;
    apiFetch<{ items: Comment[] }>(`/api/admin/super-admin/comments?cycle_id=${cycleId}&target_id=${office.id}`)
      .then(data => { if (active) setComments(data.items); })
      .catch((cause: Error) => { if (active) setError(cause.message); });
    return () => { active = false; };
  }, [cycleId, office.id]);

  async function analyze() {
    setAnalyzing(true);
    setAnalysisError("");
    try {
      setAnalysis(await apiFetch<CommentAnalysis>(
        `/api/admin/super-admin/comment-analysis?cycle_id=${cycleId}&target_id=${office.id}`,
      ));
    } catch (cause) {
      setAnalysisError(cause instanceof Error ? cause.message : "Could not analyze comments.");
    } finally {
      setAnalyzing(false);
    }
  }

  return (
    <section aria-labelledby="office-comments-title" className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div>
        <h2 id="office-comments-title" className="text-lg font-bold text-slate-900">{office.name}</h2>
        {office.office_head_name?.trim() && (
          <p className="mt-1 text-sm text-slate-700">{office.office_head_name.trim()}</p>
        )}
        {comments && <p className="mt-1 text-sm text-slate-600">{comments.length} {comments.length === 1 ? "comment" : "comments"}</p>}
      </div>
      <section aria-labelledby="comment-analysis-title" className="rounded-xl border border-teal-200 bg-teal-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 id="comment-analysis-title" className="font-semibold text-teal-950">Comment analysis</h3>
            <p className="mt-1 text-sm text-teal-900">Local analysis of the comments shown for this office. Results are estimates.</p>
            <p className="mt-1 text-xs text-teal-800">
              Sentiment model: <a className="underline" href="https://huggingface.co/tabularisai/multilingual-sentiment-analysis" target="_blank" rel="noreferrer">Tabularis AI Multilingual Sentiment Analysis</a> (CC BY-NC 4.0).
            </p>
          </div>
          <button type="button" onClick={analyze} disabled={analyzing || !comments?.length}
            className="rounded-lg bg-teal-800 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-900 disabled:opacity-60">
            {analyzing ? "Analyzing…" : analysis ? "Refresh analysis" : "Analyze comments"}
          </button>
        </div>
        {analyzing && <p role="status" className="mt-3 text-sm text-teal-900">The local model may take a little longer the first time it loads.</p>}
        {analysisError && <p role="alert" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{analysisError}</p>}
        {analysis && (
          <div aria-live="polite" className="mt-4 space-y-4">
            <p className="text-sm text-teal-950">Analyzed {analysis.comment_count} visible {analysis.comment_count === 1 ? "comment" : "comments"}.</p>
            {analysis.comment_count === 0 ? (
              <p className="text-sm text-teal-900">No visible comments are available for analysis.</p>
            ) : (
              <>
                <div>
                  <h4 className="text-sm font-semibold text-teal-950">Sentiment</h4>
                  <ul className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                    {analysis.sentiment.map(item => (
                      <li key={item.label} className="rounded-lg bg-white p-3 text-sm">
                        <span className="block font-medium text-slate-700">{item.label}</span>
                        <span className="mt-1 block font-semibold tabular-nums text-slate-950">{item.count} ({item.percentage}%)</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-teal-950">Recurring themes</h4>
                  {analysis.themes.length ? (
                    <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                      {analysis.themes.map((theme, index) => (
                        <li key={`${theme.name}:${index}`} className="rounded-lg bg-white p-3 text-sm">
                          <span className="block font-semibold text-slate-900">{theme.name}</span>
                          <span className="mt-1 block text-slate-600">
                            {theme.comment_count} {theme.comment_count === 1 ? "comment" : "comments"} · {theme.keywords.join(", ")}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="mt-2 text-sm text-slate-700">No recurring themes could be extracted.</p>}
                </div>
              </>
            )}
          </div>
        )}
      </section>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {!error && comments === null && <AdminLoadingSkeleton label="Loading comments…" className="p-4" />}
      {comments?.length === 0 && <p className="text-sm text-slate-600">No comments for this office in the selected cycle.</p>}
      {!!groupedComments?.length && (
        <div className="space-y-3">
          {groupedComments.map(group => (
            <section key={group.question} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <h3 className="text-sm font-semibold text-slate-700">{group.question}</h3>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-900">
                {group.answers.map(answer => (
                  <li key={answer.key} className="whitespace-pre-wrap wrap-anywhere">{answer.body}</li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      {comments && limit < comments.length && (
        <button type="button" onClick={() => setLimit(limit + 25)} className="text-sm font-semibold text-teal-800 underline underline-offset-4">
          Show more comments
        </button>
      )}
    </section>
  );
}

export default function SuperAdminCommentsPage() {
  const [options, setOptions] = useState<Options | null>(null);
  const [cycleId, setCycleId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    apiFetch<Options>("/api/admin/results/options")
      .then(data => { if (active) setOptions(data); })
      .catch((cause: Error) => { if (active) setError(cause.message); });
    return () => { active = false; };
  }, []);

  const cycle = options?.cycles.find(item => String(item.id) === cycleId) ?? options?.cycles[0];
  const offices = options?.targets.filter(item => cycle?.target_ids.includes(item.id)) ?? [];
  const office = offices.find(item => String(item.id) === targetId);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <ReviewPageHeader title="Comments" description="Browse written feedback by evaluation cycle and office." />
      {error && <p role="alert" className="rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}
      {!error && !options && <AdminLoadingSkeleton label="Loading evaluation cycles…" className="p-4" />}
      {options && !cycle && <p className="text-sm text-slate-600">No evaluation cycles are available.</p>}
      {cycle && (
        <section aria-label="Comment filters" className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-2">
          <label className="min-w-0 text-sm font-semibold text-slate-700">
            Evaluation cycle
            <select value={cycle.id} onChange={event => { setCycleId(event.target.value); setTargetId(""); }} className={selectClass}>
              {options?.cycles.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
          <SearchableSelect
            key={cycle.id}
            id="comments-office-search"
            label="Office"
            value={targetId}
            options={offices.map(item => ({
              value: String(item.id),
              label: item.name,
              selectedLabel: [item.name, item.office_head_name?.trim()].filter(Boolean).join(" - "),
              description: item.office_head_name?.trim() || undefined,
              searchText: `${item.name} ${item.office_head_name?.trim() ?? ""}`,
            }))}
            onChange={setTargetId}
            disabled={!offices.length}
            placeholder={offices.length ? "Search office or head" : "No offices available"}
            emptyMessage="No offices match that keyword."
          />
        </section>
      )}
      {cycle && office && (
        <OfficeComments key={`${cycle.id}:${office.id}`} cycleId={cycle.id} office={office} />
      )}
      {cycle && !office && (
        <p role="status" className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
          {offices.length ? "Select an office to view its comments." : "No offices are available for this cycle."}
        </p>
      )}
    </div>
  );
}
