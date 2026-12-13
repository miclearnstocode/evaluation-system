import { apiUrl } from "../lib/api";

const categoryLabels = {
  error: "Error",
  bug: "Bug",
  concern: "Concern",
  recommendation: "Recommendation",
};

export type IssueReport = {
  id: number;
  title: string;
  description: string;
  category: keyof typeof categoryLabels;
  created_at: string;
  reporter_email?: string;
  has_image?: 0 | 1;
};

const dateFormat = new Intl.DateTimeFormat("en-PH", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Manila",
});

export default function IssueReportList({ reports }: { reports: IssueReport[] }) {
  if (reports.length === 0) return <p className="text-sm text-slate-600">No reports yet.</p>;
  return (
    <ul className="space-y-3">
      {reports.map(report => (
        <li key={report.id}>
          <details className="rounded-xl border border-slate-200 bg-white p-4">
            <summary className="cursor-pointer wrap-anywhere text-sm font-semibold text-[#15324C]">
              {report.title}
              <span className="mt-1 block text-xs font-normal text-slate-600">
                {categoryLabels[report.category]} · <time dateTime={report.created_at}>{dateFormat.format(new Date(report.created_at))}</time>
                {report.reporter_email && <> · {report.reporter_email}</>}
              </span>
            </summary>
            <p className="mt-3 whitespace-pre-wrap wrap-anywhere border-t border-slate-100 pt-3 text-sm leading-6 text-slate-700">{report.description}</p>
            {!!report.has_image && (
              <a href={apiUrl(`/api/admin/issue-reports/${report.id}/image`)} target="_blank" rel="noopener noreferrer"
                className="mt-3 inline-block text-sm font-semibold text-teal-800 underline">
                Open attached image
              </a>
            )}
          </details>
        </li>
      ))}
    </ul>
  );
}
