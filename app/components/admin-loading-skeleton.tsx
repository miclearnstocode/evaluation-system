export default function AdminLoadingSkeleton({
  label,
  rows = 3,
  className = "",
}: {
  label: string;
  rows?: number;
  className?: string;
}) {
  return (
    <div role="status" className={`min-w-0 ${className}`}>
      <span className="sr-only">{label}</span>
      <div aria-hidden="true" className="space-y-3 motion-safe:animate-pulse">
        {Array.from({ length: rows }, (_, index) => (
          <div key={index} className="flex items-center justify-between gap-4 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <div className="min-w-0 flex-1 space-y-2">
              <div className="h-3 w-2/3 max-w-52 rounded bg-slate-200" />
              <div className="h-2.5 w-1/2 max-w-36 rounded bg-slate-200/70" />
            </div>
            <div className="h-5 w-14 shrink-0 rounded-full bg-capsu-sky-tint" />
          </div>
        ))}
      </div>
    </div>
  );
}
