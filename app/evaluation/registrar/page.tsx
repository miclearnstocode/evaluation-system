"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import EvaluationForm from "./client-form";

function EvaluationPageContent() {
  const searchParams = useSearchParams();
  const cycleId = searchParams.get("cycleId") ?? "";
  const targetId = searchParams.get("targetId") ?? "";
  return <EvaluationForm key={`${cycleId}:${targetId}`} cycleId={cycleId} targetId={targetId} />;
}

export default function RegistrarEvaluationPage() {
  return (
    <Suspense fallback={<p className="p-8 text-center text-gray-500">Loading evaluation…</p>}>
      <EvaluationPageContent />
    </Suspense>
  );
}
