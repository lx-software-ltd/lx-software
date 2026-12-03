/** All shows every stage except merged and suppressed rows. */
export function matchesProspectStage(stage: string | undefined, selected: string): boolean {
  const value = stage || "discovered";
  if (!selected) return value !== "suppressed";
  return value === selected;
}

/** District filter matches a partial, case-insensitive name. "Sou" matches Southern. */
export function matchesProspectDistrict(district: string | undefined, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return (district || "").toLowerCase().includes(needle);
}
