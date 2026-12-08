import type { ReactNode } from "react";
import Walkthrough from "../components/walkthrough";

const steps = [
  {
    href: "/evaluation",
    target: "#target-selection",
    title: "Search for an office",
    instruction: "Search by office, office head, or campus to find a target you can evaluate.",
  },
  {
    href: "/evaluation",
    target: "#target-listbox",
    title: "Start an evaluation",
    instruction: "Tap an office marked Pending in the highlighted list to open its details and continue.",
    awaitAction: "open-evaluation",
  },
  {
    href: "/evaluation/registrar",
    target: '[data-evaluation-rating], [data-evaluation-screening]:not(section:has([data-evaluation-rating]) *)',
    title: "Choose a score",
    instruction: "Answer the screening prompt first if one appears. Then tap a highlighted rating from 1 to 5, or tap N/A if you cannot assess the statement. Your selection advances the guide.",
    awaitAction: "choose-rating",
    allowBack: false,
  },
  {
    href: "/evaluation/registrar",
    target: "#evaluation-form-action",
    title: "Submit your evaluation",
    instruction: "Finish the applicable questions and use the highlighted Next module button until you reach the final module. Add optional written feedback, then tap the highlighted Submit evaluation button. The guide continues after your answers are saved.",
    allowBack: false,
    awaitAction: "submit-evaluation",
  },
  {
    href: "/evaluation/registrar",
    target: "#evaluation-submitted-title",
    title: "Confirm your submission",
    instruction: "Evaluation submitted confirms your answers were saved. Tap Next step to return to My Evaluations.",
    allowBack: false,
  },
  {
    href: "/evaluation",
    target: "#submitted-evaluations-title",
    title: "Review submitted answers",
    allowBack: false,
    instruction: "After submitting, return to My Evaluations. Find the office under Submitted evaluations and tap View answers to review your responses by module.",
  },
] as const;

export default function EvaluationLayout({ children }: { children: ReactNode }) {
  return <Walkthrough steps={steps} tutorialHref="/evaluation">{children}</Walkthrough>;
}
