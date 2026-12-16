import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Privacy Policy | CAPSU Evaluation System",
  description: "How the CAPSU Evaluation System collects, uses, protects, and retains personal and evaluation data.",
};

export default function PrivacyPolicyPage() {
  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-4 sm:px-8">
          <Link href="/" className="flex items-center gap-3">
            <Image src="/capsu-logo.webp" alt="Capiz State University" width={44} height={44} className="size-10 rounded-lg object-contain sm:size-11" />
            <span className="text-sm font-semibold tracking-tight text-[#0C356A] sm:text-base">CAPSU Evaluation System</span>
          </Link>
          <Link href="/" className="rounded-full border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-600 hover:border-teal-600 hover:text-teal-700">
            Back to sign in
          </Link>
        </div>
      </header>

      <article className="mx-auto max-w-3xl px-5 py-10 sm:px-8 sm:py-14">
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-teal-700">Legal</p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-[#0C356A] sm:text-4xl">Privacy Policy</h1>
          <p className="mt-3 text-sm text-slate-500">Effective date: December 7, 2026</p>

          <div className="mt-8 space-y-8 text-sm leading-7 text-slate-700">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Scope and purpose</h2>
              <p className="mt-2">
                This Privacy Policy explains how the Capiz State University (CAPSU) Evaluation System
                processes personal information used for account access and anonymous institutional
                evaluations. The system applies to students, faculty, staff, officers, and
                administrators who use it.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Information we collect</h2>
              <p className="mt-2">The system may collect and store:</p>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                <li>Name and CAPSU email address</li>
                <li>Password in encrypted form</li>
                <li>Position role, campus or location, office assignments, and years of service</li>
                <li>Evaluation participation records showing that an eligible evaluator completed a target evaluation</li>
                <li>Administrative audit records for authorized system and results activities</li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. How evaluation data is kept anonymous</h2>
              <p className="mt-2">
                Evaluation answers and comments are stored without a linked user identity or account.
                Participation records indicate only that a submission occurred and are not used to
                expose individual answers. Comments are moderated and results are disclosed only as
                aggregated totals after a reporting threshold is reached.
              </p>
              <p className="mt-3">
                Evaluators must not enter names, email addresses, student numbers, dates of birth,
                or other details that may reveal their identity or the identity of another person
                in free-text comments.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">4. Purpose and lawful use</h2>
              <p className="mt-2">
                Personal and evaluation information is used to authenticate users, determine
                eligibility, prevent duplicate submissions, operate evaluation cycles, produce
                authorized aggregate reports, and support university accountability and audit
                requirements.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">5. Data sharing and access</h2>
              <p className="mt-2">
                Access is limited to authorized personnel according to assigned roles and
                operational need. Individual answers are not disclosed in reports. Aggregate
                results and approved comments are made available only under the system&apos;s
                reporting and minimum-response rules.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">6. Retention and security</h2>
              <p className="mt-2">
                Account and participation information is retained only for as long as necessary for
                system operation, reporting, audit, and university requirements. Passwords are
                encrypted, access is role-based, and evaluation records are designed to prevent
                linking answers to accounts.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">7. Data rights and requests</h2>
              <p className="mt-2">
                Subject to applicable university policy and law, you may request access to or
                correction of account information. Some participation or evaluation records may
                be considered non-personalized and cannot be traced back to you.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">8. Privacy concerns</h2>
              <p className="mt-2">
                For privacy questions or concerns, contact CAPSU&apos;s Data Privacy Officer at{" "}
                <a href="mailto:dpo@capsu.edu.ph" className="font-semibold text-teal-800 underline underline-offset-4">
                  dpo@capsu.edu.ph
                </a>
                .
              </p>
            </section>
          </div>
        </div>
      </article>
    </main>
  );
}
