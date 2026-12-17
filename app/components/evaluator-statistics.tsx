"use client";

import AdminLoadingSkeleton from "./admin-loading-skeleton";
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import { getTargetLocationLabel } from "../lib/targets";

type Statistics = {
  campuses: {
    id: number | null;
    name: string;
    total: number;
    roles: { position_role: string | null; total: number }[];
  }[];
};

const roleNames: Record<string, string> = {
  student_leader: "Student Leader",
  teaching_faculty: "Teaching Faculty",
  non_teaching_staff: "Non-Teaching Staff",
  campus_administrator_satellite_director: "Campus Administrator / Satellite College Director",
  director: "Director",
  vice_president: "Vice President",
};

const roleColors: Record<string, string> = {
  student_leader: "#15835d",
  teaching_faculty: "#2464b4",
  non_teaching_staff: "#0C356A",
  campus_administrator_satellite_director: "#6d429f",
  director: "#a75415",
  vice_president: "#0c7580",
};

function roundedSlice(start: number, end: number) {
  const outer = 48;
  const inner = 30;
  const sweep = (end - start) * 2 * Math.PI;
  const gap = Math.min(0.035, sweep / 7);
  const from = start * 2 * Math.PI + gap;
  const to = end * 2 * Math.PI - gap;
  const corner = Math.min(4, inner * (to - from) / 4);
  const point = (radius: number, angle: number) =>
    `${50 + radius * Math.sin(angle)} ${50 - radius * Math.cos(angle)}`;
  const outerInset = corner / outer;
  const innerInset = corner / inner;
  const outerArc = to - from - 2 * outerInset > Math.PI ? 1 : 0;
  const innerArc = to - from - 2 * innerInset > Math.PI ? 1 : 0;
  return [
    `M ${point(outer, from + outerInset)}`,
    `A ${outer} ${outer} 0 ${outerArc} 1 ${point(outer, to - outerInset)}`,
    `Q ${point(outer, to)} ${point(outer - corner, to)}`,
    `L ${point(inner + corner, to)}`,
    `Q ${point(inner, to)} ${point(inner, to - innerInset)}`,
    `A ${inner} ${inner} 0 ${innerArc} 0 ${point(inner, from + innerInset)}`,
    `Q ${point(inner, from)} ${point(inner + corner, from)}`,
    `L ${point(outer - corner, from)}`,
    `Q ${point(outer, from)} ${point(outer, from + outerInset)} Z`,
  ].join(" ");
}

function CampusCard({ campus }: { campus: Statistics["campuses"][number] }) {
  let end = 0;
  const segments = campus.roles.map(({ position_role, total }) => {
    const share = campus.total ? total / campus.total : 0;
    const start = end;
    end += share;
    return {
      key: position_role ?? "unassigned",
      label: position_role ? roleNames[position_role] ?? position_role : "Unassigned",
      color: roleColors[position_role ?? ""] ?? "#596579",
      total,
      share,
      start,
      end,
    };
  });
  const percentage = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 1 });

  return (
    <section className="relative isolate min-w-0 overflow-hidden rounded-3xl border border-blue-100 bg-white p-5 shadow-sm last:odd:lg:col-span-2 sm:p-7">
      <div aria-hidden="true" className="pointer-events-none absolute -bottom-28 -left-16 -z-10 size-60 rounded-full border-[2rem] border-sky-100/60 bg-sky-50" />
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#0C356A]">{getTargetLocationLabel(campus.name, campus.id === 28)}</h2>
          <p className="mt-1 text-sm text-slate-600">Role distribution</p>
        </div>
        <span className="rounded-full bg-teal-50 px-4 py-1.5 text-sm font-semibold tabular-nums text-teal-900">{campus.total.toLocaleString()} total</span>
      </header>
      <div className="mt-5 flex flex-col items-center gap-5 sm:flex-row">
        <div aria-hidden="true" className="relative grid size-40 shrink-0 place-items-center sm:size-44">
          <svg viewBox="0 0 100 100" className="absolute inset-0 size-full">
            <circle cx="50" cy="50" r="39" fill="none" stroke="#e2e8f0" strokeWidth="18" />
            {segments.filter(segment => segment.share > 0).map(segment => segment.share === 1 ? (
              <circle key={segment.key} cx="50" cy="50" r="39" fill="none" stroke={segment.color} strokeWidth="18" />
            ) : (
              <path key={segment.key} d={roundedSlice(segment.start, segment.end)} fill={segment.color} />
            ))}
          </svg>
        </div>
        <ul aria-label={`Evaluator roles at ${campus.name}`} className="w-full max-w-md space-y-3 text-sm">
          {segments.map(segment => (
            <li key={segment.key} className="flex items-center gap-2 text-slate-800">
              <span aria-hidden="true" className="size-3 shrink-0 rounded-full" style={{ backgroundColor: segment.color }} />
              <span className="min-w-0 flex-1 wrap-anywhere font-medium">{segment.label}</span>
              <span className="shrink-0 font-semibold tabular-nums">{segment.total.toLocaleString()} <span className="font-normal text-slate-600">({percentage.format(segment.share)})</span></span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export default function EvaluatorStatistics() {
  const [data, setData] = useState<Statistics | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<Statistics>("/api/admin/evaluator-statistics", { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setData(result); })
      .catch(() => {
        if (!controller.signal.aborted) setError("Evaluator statistics could not be loaded.");
      });
    return () => controller.abort();
  }, []);

  return (
    <div className="mx-auto max-w-7xl space-y-5 xl:flex xl:h-[calc(100dvh-8.375rem)] xl:flex-col xl:gap-5 xl:space-y-0">
      <header className="relative isolate flex shrink-0 flex-wrap items-center justify-between gap-4 overflow-hidden rounded-3xl border border-blue-100 bg-white p-5 shadow-sm sm:p-7">
        <div aria-hidden="true" className="pointer-events-none absolute -right-24 -top-28 -z-10 size-96 rounded-full border-[2.5rem] border-sky-100/70 bg-sky-200/70" />
        <div>
          <h1 id="evaluator-statistics-title" className="text-2xl font-bold tracking-tight text-[#0C356A] sm:text-3xl">Evaluator Statistics</h1>
          <p className="mt-2 text-sm text-slate-600">Registered evaluator accounts by campus and role, including inactive accounts.</p>
        </div>
        {data && <p className="rounded-full bg-sky-100 px-4 py-2 text-sm font-bold tabular-nums text-[#0C356A]">{data.campuses.reduce((total, campus) => total + campus.total, 0).toLocaleString()} evaluators</p>}
      </header>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      {!error && !data && <AdminLoadingSkeleton label="Loading evaluator statistics…" className="p-4" />}
      {data?.campuses.length === 0 && <p className="text-sm text-slate-600">No evaluator accounts yet.</p>}
      {data && data.campuses.length > 0 && (
        <div className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm xl:flex-1">
          <div role="region" aria-labelledby="evaluator-statistics-title" tabIndex={0}
            className="max-h-[60dvh] min-h-0 overflow-auto overscroll-contain bg-slate-50 p-4 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-700 xl:max-h-none xl:flex-1">
            <div className="grid items-start gap-5 lg:grid-cols-2">
              {data.campuses.map(campus => <CampusCard key={campus.id ?? "unassigned"} campus={campus} />)}
            </div>
          </div>
          <div aria-hidden="true" className="h-4 shrink-0 border-t border-slate-200" />
        </div>
      )}
    </div>
  );
}
