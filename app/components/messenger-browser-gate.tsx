"use client";

import { useEffect, useState } from "react";

export default function MessengerBrowserGate() {
  const [insideMessenger, setInsideMessenger] = useState(false);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      setInsideMessenger(/FBAN|FBAV|FB_IAB|Messenger/i.test(navigator.userAgent));
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);

  if (!insideMessenger) return null;

  return (
    <div
      className="fixed inset-0 z-[100] flex min-h-dvh items-center justify-center bg-slate-950/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="messenger-browser-title"
    >
      <section className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl sm:p-8">
        <p className="text-sm font-semibold uppercase tracking-wide text-capsu-blue">
          CAPSU Evaluation System
        </p>
        <h1 id="messenger-browser-title" className="mt-3 text-2xl font-bold text-capsu-deep-blue">
          Open this page in your browser
        </h1>
        <p className="mt-3 leading-6 text-slate-700">
          For sign-in to work reliably, continue in your phone&apos;s browser instead of Messenger&apos;s in-app browser.
        </p>
        <ol className="mt-5 list-decimal space-y-2 pl-5 leading-6 text-slate-700">
          <li>Tap the three-dot menu in the top-right corner of Messenger.</li>
          <li>Choose <strong>Open in browser</strong> or <strong>Open externally</strong>.</li>
        </ol>
        <p className="mt-4 text-sm leading-6 text-slate-600">
          If that option is unavailable, copy this page&apos;s link and paste it into Safari or Chrome.
        </p>
      </section>
    </div>
  );
}
