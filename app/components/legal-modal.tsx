"use client";

import { useEffect, useRef } from "react";

export type LegalDocument = "privacy" | "terms";

const privacySections = [
  {
    title: "Information we collect",
    paragraphs: [
      "The system may collect and store your name, CAPSU email address, encrypted password, position role, campus or location, office assignments, years of service, and evaluation participation records.",
    ],
  },
  {
    title: "How evaluation data is kept anonymous",
    paragraphs: [
      "Evaluation answers and comments are stored without a linked user identity or account. Participation records indicate only that an evaluation was completed and are not used to expose individual answers.",
      "Do not enter names, email addresses, student numbers, dates of birth, or other identifying details in free-text comments.",
    ],
  },
  {
    title: "Purpose and access",
    paragraphs: [
      "Personal information is used to authenticate users, determine eligibility, prevent duplicate submissions, operate evaluation cycles, produce authorized aggregate reports, and support university accountability.",
      "Access is limited by assigned roles. Individual answers are not disclosed in reports.",
    ],
  },
  {
    title: "Retention and your rights",
    paragraphs: [
      "Information is retained only as necessary for system operation, reporting, audit, and university requirements. Passwords are encrypted and access is role-based.",
      "Subject to applicable policy and law, you may request access to or correction of account information. Some evaluation records cannot be traced back to an individual.",
    ],
  },
  {
    title: "Privacy concerns",
    paragraphs: [
      "For privacy questions or concerns, contact CAPSU's Data Privacy Officer at dpo@capsu.edu.ph.",
    ],
  },
];

const termsSections = [
  {
    title: "Acceptance",
    paragraphs: [
      "By creating an account or using the CAPSU Evaluation System, you agree to these Terms of Use and to the Privacy Policy.",
    ],
  },
  {
    title: "Account responsibility",
    paragraphs: [
      "Provide accurate registration information and use only the account assigned or created for you. Keep your password confidential and do not allow another person to use your account.",
    ],
  },
  {
    title: "Appropriate use",
    paragraphs: [
      "Do not submit evaluations for anyone else, bypass eligibility or duplicate-submission controls, access unauthorized accounts or functions, interfere with system operation, or post unlawful, abusive, discriminatory, threatening, or identifying content.",
    ],
  },
  {
    title: "Evaluation conduct",
    paragraphs: [
      "Evaluations must be honest, relevant, respectful, and based on your experience. Do not include names or details that identify you or another person. Submitted evaluations cannot be edited or deleted.",
    ],
  },
  {
    title: "Anonymity and reporting",
    paragraphs: [
      "The system separates accounts from submitted answers, but distinctive details in a comment may weaken anonymity. Reports use aggregate results and may hide small result sets to protect confidentiality.",
    ],
  },
  {
    title: "Privacy questions",
    paragraphs: [
      "Questions about these terms or personal data may be directed to CAPSU's Data Privacy Officer at dpo@capsu.edu.ph.",
    ],
  },
];

export default function LegalModal({
  document,
  onClose,
}: {
  document: LegalDocument | null;
  onClose: () => void;
}) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!document) return;

    const previousOverflow = window.document.body.style.overflow;
    window.document.body.style.overflow = "hidden";

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }

    window.addEventListener("keydown", handleKeyDown);
    requestAnimationFrame(() => {
      panelRef.current?.focus();
    });

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.document.body.style.overflow = previousOverflow;
    };
  }, [document, onClose]);

  if (!document) return null;

  const isPrivacy = document === "privacy";
  const title = isPrivacy ? "Privacy Policy" : "Terms of Use";
  const sections = isPrivacy ? privacySections : termsSections;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 p-3 backdrop-blur-sm sm:p-6"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="legal-modal-title"
        tabIndex={-1}
        className="flex max-h-[calc(100dvh-1.5rem)] w-full max-w-2xl flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl outline-none sm:max-h-[calc(100dvh-3rem)]"
      >
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-7 sm:py-5">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-teal-700">Legal</p>
            <h2 id="legal-modal-title" className="mt-1 text-xl font-bold tracking-tight text-[#1F3A5F] sm:text-2xl">
              {title}
            </h2>
            <p className="mt-1 text-xs text-slate-500">Effective date: December 7, 2026</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={`Close ${title}`}
            className="flex size-9 shrink-0 items-center justify-center rounded-full border border-slate-200 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
          >
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="size-5" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </header>

        <div className="overflow-y-auto px-5 py-5 sm:px-7 sm:py-6">
          <div className="space-y-6 text-sm leading-7 text-slate-700">
            {sections.map((section) => (
              <section key={section.title}>
                <h3 className="font-bold text-slate-900">{section.title}</h3>
                {section.paragraphs.map((paragraph) => (
                  <p key={paragraph} className="mt-1.5">
                    {paragraph.includes("dpo@capsu.edu.ph") ? (
                      <>
                        {paragraph.replace("dpo@capsu.edu.ph", "")}
                        <a href="mailto:dpo@capsu.edu.ph" className="font-semibold text-teal-800 underline underline-offset-4">
                          dpo@capsu.edu.ph
                        </a>
                        {paragraph.endsWith("dpo@capsu.edu.ph.") ? "." : ""}
                      </>
                    ) : paragraph}
                  </p>
                ))}
              </section>
            ))}
          </div>
        </div>

        <footer className="border-t border-slate-200 bg-slate-50 px-5 py-4 text-right sm:px-7">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-[#0F9D8A] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#0C8575]"
          >
            Close
          </button>
        </footer>
      </div>
    </div>
  );
}
