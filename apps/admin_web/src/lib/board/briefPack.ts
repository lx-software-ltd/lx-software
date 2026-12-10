/** Characters of the company brief the context pack renders. Matches `MAX_BRIEF_CHARS`. */
export const BOARD_BRIEF_PACK_CHARS = 12000;

function grouped(value: number): string {
  return value.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/** Warning shown while the founder types a brief the pack will cut. */
export function briefPackWarning(markdown: string): string | null {
  const omitted = Math.max(0, markdown.length - BOARD_BRIEF_PACK_CHARS);
  if (omitted === 0) return null;
  return (
    `The board reads the first ${grouped(BOARD_BRIEF_PACK_CHARS)} characters. ` +
    `${grouped(omitted)} characters at the end are left out.`
  );
}
