"use client";

import { Suspense, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { useWalkthroughNavigation } from "../../components/walkthrough";
import EvaluationForm from "./client-form";

function EvaluationPageContent() {
  const searchParams = useSearchParams();
  const cycleId = searchParams.get("cycleId") ?? "";
  const targetId = searchParams.get("targetId") ?? "";
  const walkthroughAction = searchParams.get("walkthrough");
  const resumeWalkthrough = useWalkthroughNavigation();

  useEffect(() => {
    if (!cycleId || !targetId || walkthroughAction !== "open-evaluation") return;
    if (resumeWalkthrough?.(walkthroughAction)) {
      const url = new URL(window.location.href);
      url.searchParams.delete("walkthrough");
      window.history.replaceState(null, "", url);
    }
  }, [cycleId, targetId, walkthroughAction, resumeWalkthrough]);

  return <EvaluationForm key={`${cycleId}:${targetId}`} cycleId={cycleId} targetId={targetId} />;
}

export default function RegistrarEvaluationPage() {
  return (
    <Suspense fallback={<p className="p-8 text-center text-gray-500">Loading evaluation…</p>}>
      <EvaluationPageContent />
    </Suspense>
  );
}
