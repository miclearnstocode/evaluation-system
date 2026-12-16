import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Terms of Use | CAPSU Evaluation System",
  description: "Terms governing responsible use of the CAPSU Evaluation System.",
};

export default function TermsOfUsePage() {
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
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-[#0C356A] sm:text-4xl">Terms of Use</h1>
          <p className="mt-3 text-sm text-slate-500">Effective date: December 7, 2026</p>

          <div className="mt-8 space-y-8 text-sm leading-7 text-slate-700">
            <section>
              <h2 className="text-lg font-bold text-slate-900">1. Acceptance</h2>
              <p className="mt-2">
                By creating an account or using the CAPSU Evaluation System, you agree to these
                Terms of Use and to the accompanying Privacy Policy. If you do not agree, do not
                access or submit evaluations through the system.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">2. Account responsibility</h2>
              <p className="mt-2">
                You must provide accurate registration information and use only the account assigned
                or created for you. Keep your password confidential and do not allow another person
                to use your account. You are responsible for activity performed through your
                authenticated account.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">3. Appropriate use</h2>
              <p className="mt-2">Users must not:</p>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                <li>Submit evaluations for anyone other than themselves</li>
                <li>Attempt to bypass eligibility, duplicate-submission, or reporting controls</li>
                <li>Access accounts, data, or functions without authorization</li>
                <li>Interfere with system operation or attempt to damage or disrupt it</li>
                <li>Upload or post unlawful, abusive, discriminatory, threatening, or identifying content</li>
              </ul>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">4. Evaluation conduct</h2>
              <p className="mt-2">
                Evaluations must be honest, relevant, respectful, and based on your experience.
                Do not include names or details that identify you or another person. Submitted
                evaluations cannot be edited or deleted after submission.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">5. Anonymity and reporting</h2>
              <p className="mt-2">
                The system is designed to separate individual accounts from submitted answers.
                However, anonymity may be weakened if a comment reveals distinctive or identifying
                details. Reports use aggregate results and may hide results that are too small to
                protect confidentiality.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">6. Administrative access</h2>
              <p className="mt-2">
                Administrative and super-administrative users may manage system configurations,
                survey cycles, participation counts, comments, results, and audit records only
                within their assigned authority. Administrative access must not be used to seek or
                disclose identifiable evaluation responses.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">7. Availability and changes</h2>
              <p className="mt-2">
                CAPSU may modify, suspend, or discontinue system features when needed for
                maintenance, security, university operations, or policy compliance. These terms may
                be updated, and the effective date will be revised when changes occur.
              </p>
            </section>

            <section>
              <h2 className="text-lg font-bold text-slate-900">8. Privacy questions</h2>
              <p className="mt-2">
                Questions about these terms or the handling of personal data may be directed to the
                Data Privacy Officer at{" "}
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
