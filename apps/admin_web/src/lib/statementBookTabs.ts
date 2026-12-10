export type StatementBookTab = "dashboard" | "expenses" | "gains" | "board" | "linkedin" | "resume";

const EXPLICIT_BOOK_TABS = new Set<StatementBookTab>(["dashboard", "expenses", "gains"]);

/** Siu Tin Dei opens Executive Board unless `?tab=` names another book tab. */
export function defaultStatementBookTab(
  hasExecutiveBoard: boolean,
  search: string,
  options?: { readonly linkedIn?: boolean; readonly resume?: boolean },
): StatementBookTab {
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const requested = params.get("tab");
  if (requested === "linkedin" && options?.linkedIn) return "linkedin";
  if (requested === "resume" && options?.resume) return "resume";
  if (requested && EXPLICIT_BOOK_TABS.has(requested as StatementBookTab)) {
    return requested as StatementBookTab;
  }
  if (hasExecutiveBoard) return "board";
  return "dashboard";
}

/** Row-editor query parameter for the open statement-book tab. */
export function rowParamForStatementTab(tab: StatementBookTab, bookKey: string, search: string): string | null {
  if (tab === "expenses" || tab === "gains") return `${bookKey}-line`;
  const section = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search).get("section");
  if (tab === "linkedin") {
    if (section === "ideas") return "linkedin-idea";
    if (section === "published") return "linkedin-posted";
    if (section === "calendar" || section === "settings") return null;
    return "linkedin-post";
  }
  if (tab === "resume") {
    if (section === "tracker") return "application";
    if (section === "tailor" || section === "settings") return null;
    return "resume";
  }
  return null;
}
