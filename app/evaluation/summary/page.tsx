import Link from "next/link";
import EvaluatorHeader from "../evaluator-header";

export default function EvaluationSummaryPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <EvaluatorHeader currentPage="form" />
      <main className="mx-auto max-w-xl px-4 py-12">
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="text-xl font-semibold text-slate-900">Submitted evaluations</h1>
          <p className="text-sm text-slate-600">
            Your answers are stored separately from your account. You can check which evaluations you submitted in My Evaluations.
          </p>
          <Link href="/evaluation/" className="inline-flex min-h-11 items-center rounded-xl bg-teal-800 px-4 text-sm font-semibold text-white">
            Back to My Evaluations
          </Link>
        </section>
      </main>
    </div>
  );
}
