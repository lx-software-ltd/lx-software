/** All shows every stage except merged and suppressed rows. */
export function matchesProspectStage(stage: string | undefined, selected: string): boolean {
  const value = stage || "discovered";
  if (!selected) return value !== "suppressed";
  return value === selected;
}

/** District box matches a partial district or neighbourhood name. "Sou" matches Southern. "Stanley" matches that neighbourhood. */
export function matchesProspectDistrict(
  district: string | undefined,
  query: string,
  neighbour?: string,
): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [district, neighbour].some((value) => (value || "").toLowerCase().includes(needle));
}
