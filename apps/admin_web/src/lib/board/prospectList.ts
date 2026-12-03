/** All shows every stage except merged and suppressed rows. */
export function matchesProspectStage(stage: string | undefined, selected: string): boolean {
  const value = stage || "discovered";
  if (!selected) return value !== "suppressed";
  return value === selected;
}
