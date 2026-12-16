import type { ReactNode } from "react";

export default function ReviewPageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <header className="relative isolate overflow-hidden rounded-3xl border-t-4 border-capsu-gold bg-linear-to-br from-capsu-banner-start via-capsu-banner-middle to-capsu-banner-end px-6 py-7 text-white shadow-lg shadow-slate-900/10 sm:px-9 sm:py-9">
      <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 -z-10 w-2/3 bg-[linear-gradient(to_right,#ffffff14_1px,transparent_1px),linear-gradient(to_bottom,#ffffff14_1px,transparent_1px)] bg-size-[28px_28px] mask-[linear-gradient(to_left,black,transparent_85%)]" />
      <div className="flex flex-wrap items-center justify-between gap-6">
        <div>
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">{title}</h1>
          <p className="mt-3 max-w-lg text-sm leading-6 text-slate-100">{description}</p>
        </div>
        {children}
      </div>
    </header>
  );
}
