export function evaluationDraftKey(accountId: number, cycleId: number, targetId: number) {
  return `capsu:evaluation-draft:v1:${accountId}:${cycleId}:${targetId}`;
}
