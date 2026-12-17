"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { apiUrl } from "../lib/api";

const categoryLabels = {
  error: "Error",
  bug: "Bug",
  concern: "Concern",
  recommendation: "Recommendation",
};

const statusLabels = { open: "Open", investigating: "Investigating", resolved: "Resolved" };
export type IssueStatus = keyof typeof statusLabels;
const statusColors: Record<IssueStatus, { badge: string; select: string }> = {
  open: { badge: "bg-amber-50 text-amber-900 ring-amber-200", select: "border-amber-200 bg-amber-50 text-amber-900" },
  investigating: { badge: "bg-slate-100 text-slate-700 ring-slate-200", select: "border-slate-300 bg-slate-100 text-slate-700" },
  resolved: { badge: "bg-teal-50 text-teal-900 ring-teal-200", select: "border-teal-200 bg-teal-50 text-teal-900" },
};

export type IssueReport = {
  id: number;
  title: string;
  description: string;
  category: keyof typeof categoryLabels;
  created_at: string;
  reporter_email?: string;
  has_image?: 0 | 1;
  status?: IssueStatus;
  diagnostic_code?: string | null;
  occurrences?: number | null;
  last_seen?: string | null;
};

const dateFormat = new Intl.DateTimeFormat("en-PH", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Manila",
});

export default function IssueReportList({ reports, onStatusChange }: {
  reports: IssueReport[];
  onStatusChange: (id: number, status: IssueStatus) => Promise<void>;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState<IssueReport | null>(null);
  const [imageStatus, setImageStatus] = useState<"loading" | "ready" | "error">("loading");
  const [pending, setPending] = useState<Record<number, boolean>>({});
  const [statusErrors, setStatusErrors] = useState<Record<number, string>>({});

  async function changeStatus(id: number, status: IssueStatus) {
    setPending((current) => ({ ...current, [id]: true }));
    setStatusErrors((current) => ({ ...current, [id]: "" }));
    try {
      await onStatusChange(id, status);
    } catch (error) {
      setStatusErrors((current) => ({ ...current, [id]: error instanceof Error ? error.message : "Status could not be updated." }));
    } finally {
      setPending((current) => ({ ...current, [id]: false }));
    }
  }


  useEffect(() => {
    const dialog = dialogRef.current;
    if (selected && dialog && !dialog.open) dialog.showModal();
  }, [selected]);

  if (reports.length === 0) return <p className="text-sm text-slate-600">No reports yet.</p>;
  return (
    <>
      <ul className="space-y-3">
        {reports.map(report => (
          <li key={report.id}>
            <details className="rounded-xl border border-slate-200 bg-white">
              <summary className="block w-full cursor-pointer list-none wrap-anywhere rounded-xl p-4 text-sm font-semibold text-[#0C356A] hover:bg-slate-50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 [&::-webkit-details-marker]:hidden">
                {report.title}
                <span className="mt-1 block text-xs font-normal text-slate-600">
                  {categoryLabels[report.category]} · <time dateTime={report.created_at}>{dateFormat.format(new Date(report.created_at))}</time>
                  {report.reporter_email && <> · {report.reporter_email}</>}
                  {" · "}
                  <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 font-semibold ring-1 ring-inset ${statusColors[report.status ?? "open"].badge}`}>
                    <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />
                    {statusLabels[report.status ?? "open"]}
                  </span>
                  {report.diagnostic_code && (
                    <> · <code className="wrap-anywhere font-mono">{report.diagnostic_code}</code>
                      {" · "}{report.occurrences ?? 1} {(report.occurrences ?? 1) === 1 ? "occurrence" : "occurrences"}
                    </>
                  )}
                </span>
              </summary>
              <div className="border-t border-slate-100 p-4">
                <p className="whitespace-pre-wrap wrap-anywhere text-sm leading-6 text-slate-700">{report.description}</p>
                {report.last_seen && (
                  <p className="mt-2 text-xs text-slate-600">Last seen <time dateTime={report.last_seen}>
                    {dateFormat.format(new Date(report.last_seen))}
                  </time></p>
                )}
                <label className="mt-3 flex flex-wrap items-center gap-2 text-sm font-medium text-slate-700">
                  Status
                  <select value={report.status ?? "open"} disabled={pending[report.id]}
                    onChange={(event) => void changeStatus(report.id, event.target.value as IssueStatus)}
                    className={`rounded-lg border px-3 py-2 text-sm ${statusColors[report.status ?? "open"].select}`}>
                    {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </label>
                {statusErrors[report.id] && <p role="alert" className="mt-2 text-sm text-red-800">{statusErrors[report.id]}</p>}
                {!!report.has_image && (
                  <button type="button" aria-haspopup="dialog" onClick={() => { setImageStatus("loading"); setSelected(report); }}
                    className="mt-3 inline-block text-sm font-semibold text-teal-800 underline">
                    {report.diagnostic_code ? "Open diagnostic snapshot" : "Open attached image"}
                  </button>
                )}
              </div>
            </details>
          </li>
        ))}
      </ul>
      <dialog ref={dialogRef} aria-labelledby="issue-image-title" onClose={() => setSelected(null)}
        className="m-auto max-h-[calc(100dvh_-_2rem)] w-[calc(100%_-_2rem)] max-w-5xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-4 shadow-2xl backdrop:bg-slate-950/60 sm:p-6">
        <header className="mb-4 flex items-start justify-between gap-4">
          <h2 id="issue-image-title" className="wrap-anywhere text-lg font-bold text-[#0C356A]">{selected?.title} · Attachment</h2>
          <button type="button" onClick={() => dialogRef.current?.close()} className="shrink-0 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold hover:bg-slate-50">Close</button>
        </header>
        {imageStatus === "loading" && <p role="status" className="text-sm text-slate-600">Loading image…</p>}
        {imageStatus === "error" && <p role="alert" className="text-sm text-red-800">The attachment could not be loaded.</p>}
        {selected && imageStatus !== "error" && (
          <Image key={selected.id} src={apiUrl(`/api/admin/issue-reports/${selected.id}/image`)}
            alt={`Attachment for ${selected.title}`} width={1200} height={800} unoptimized
            onLoad={() => setImageStatus("ready")} onError={() => setImageStatus("error")}
            className={`mx-auto h-auto max-h-[72dvh] w-auto max-w-full object-contain ${imageStatus === "loading" ? "invisible absolute" : ""}`} />
        )}
      </dialog>
    </>
  );
}
