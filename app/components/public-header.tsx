import Image from "next/image";
import Link from "next/link";

const links = [
  { href: "/", label: "Sign in", icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0 2c-4.4 0-8 2.2-8 5v2h16v-2c0-2.8-3.6-5-8-5Z" },
  { href: "/announcements/", label: "Announcements", icon: "M3 9v5a2 2 0 0 0 2 2h1l2 5h3l-2-5h2l7 4V4l-7 4H5a2 2 0 0 0-2 1Zm2 1h5v4H5Zm15 0h2v4h-2Z" },
  { href: "/report/", label: "Report an issue", icon: "M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm7 2v5h5ZM7 12v2h9v-2Zm0 4v2h6v-2Z" },
] as const;

export default function PublicHeader({ current }: { current: (typeof links)[number]["href"] }) {
  return (
    <header className="sticky top-0 z-20 px-3 pt-3 sm:px-5">
      <div className="relative isolate mx-auto flex max-w-7xl flex-col gap-2 overflow-hidden rounded-2xl border border-slate-100 bg-white px-4 py-3 shadow-[0_8px_26px_#123e7524] sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:gap-5 xl:pl-9 xl:pr-26">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
          <span className="absolute -bottom-10 -left-12 h-24 w-28 rotate-27 rounded-br-full bg-capsu-sky-tint sm:h-28 sm:w-36" />
          <span className="absolute -bottom-12 -left-12 h-22 w-27 rotate-30 rounded-br-full bg-capsu-sky sm:h-26 sm:w-35" />
          <span className="absolute -right-23 -bottom-9 hidden h-40 w-41 -skew-x-35 rounded-tl-2xl bg-capsu-gold xl:block" />
          <span className="absolute -right-27 -bottom-9 hidden h-40 w-41 -skew-x-35 rounded-tl-2xl bg-capsu-sky xl:block" />
          <span className="absolute -right-29 -bottom-9 hidden h-40 w-41 -skew-x-35 rounded-tl-2xl bg-capsu-banner-end xl:block" />
          <span className="absolute -right-35 -bottom-9 hidden h-40 w-41 -skew-x-35 rounded-tl-2xl bg-capsu-banner-start xl:block" />
        </div>
        <Link href="/" className="flex min-w-0 items-center gap-3 rounded-lg py-1 focus-visible:outline-2 focus-visible:outline-blue-700 sm:gap-4">
          <Image src="/capsu-logo.webp" alt="" width={64} height={64} className="size-11 shrink-0 object-contain sm:size-14" />
          <span className="min-w-0 border-l-2 border-[#17365d] pl-3 sm:pl-4">
            <span className="block text-base font-bold leading-tight tracking-tight text-[#0C356A] sm:text-xl xl:text-2xl">CAPSU Evaluation System</span>
          </span>
        </Link>
        <nav aria-label="Public pages" className="flex min-w-0 flex-wrap items-center gap-y-1 py-1 lg:shrink-0">
          {links.map(({ href, label, icon }, index) => (
            <div key={href} className={index ? "sm:border-l sm:border-slate-300 sm:px-1.5" : "sm:pr-1.5"}>
              <Link href={href} aria-current={current === href ? "page" : undefined}
                className="relative inline-flex min-h-11 items-center gap-1.5 rounded-full px-2.5 text-xs font-semibold text-[#334963] transition-colors hover:bg-blue-50 hover:text-[#0C356A] focus-visible:outline-2 focus-visible:outline-blue-700 aria-[current=page]:bg-[#e0edfc] aria-[current=page]:text-[#0C356A] aria-[current=page]:after:absolute aria-[current=page]:after:inset-x-3 aria-[current=page]:after:bottom-0 aria-[current=page]:after:h-0.75 aria-[current=page]:after:rounded-full aria-[current=page]:after:bg-[#0C356A] sm:gap-2 sm:px-3 sm:text-sm xl:px-4">
                <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4 shrink-0 fill-current sm:size-5">
                  <path d={icon} fillRule="evenodd" />
                </svg>
                {label}
              </Link>
            </div>
          ))}
        </nav>
      </div>
    </header>
  );
}
