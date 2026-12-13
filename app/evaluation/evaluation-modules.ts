export const EVALUATION_MODULES = [
  {
    id: "A",
    title: "Service Performance",
    screening: "During this evaluation cycle, have you personally interacted with or received assistance or services from the Head of Office being evaluated?",
  },
  {
    id: "B",
    title: "Leadership Practices",
    screening: "Have you directly observed the Head of Office leading personnel, conducting meetings, facilitating collaboration, or making decisions involving stakeholders?",
  },
  {
    id: "C",
    title: "Management and Accountability",
    screening: "Have you directly participated in or observed the planning, implementation, monitoring, or management of this office’s operations?",
  },
  { id: "other", title: "Additional survey sections" },
  { id: "D", title: "Overall Satisfaction" },
] as const;

export type EvaluationModule<T> = (typeof EVALUATION_MODULES)[number] & { sections: T[] };

export function groupEvaluationSections<T extends { title: string }>(sections: readonly T[]): EvaluationModule<T>[] {
  const modules = EVALUATION_MODULES.map(module => ({ ...module, sections: [] as T[] }));
  const byId = new Map(modules.map(module => [module.id.toLowerCase(), module]));
  for (const section of sections) {
    const title = section.title.trim().toLowerCase();
    const explicitModule = title.match(/^module\s+([a-d])\b/)?.[1];
    const moduleId = explicitModule ?? (
      /overall satisfaction|qualitative feedback|additional comments|^comments$|^feedback$/.test(title) ? "d"
        : /management|accountability/.test(title) ? "c"
        : /leadership/.test(title) ? "b"
        : /service performance|responsiveness|professionalism|communication|quality of service/.test(title) ? "a"
        : "other"
    );
    byId.get(moduleId)?.sections.push(section);
  }
  return modules.filter(module => module.sections.length > 0);
}
