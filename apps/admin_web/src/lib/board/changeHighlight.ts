export type ChangeHighlightKind = "same" | "removed" | "added";

export type ChangeHighlightSegment = {
  readonly text: string;
  readonly kind: ChangeHighlightKind;
};

/**
 * Word-level before/after highlight, matching the Siu Tin Dei admin audit:
 * a shared prefix and suffix stay plain, and the differing middle is marked.
 * A pure insertion or deletion marks the whole side, as the audit does when
 * one middle is empty.
 */
export function highlightChangeText(before: string, after: string): {
  readonly before: readonly ChangeHighlightSegment[];
  readonly after: readonly ChangeHighlightSegment[];
} {
  if (before === after) {
    return {
      before: before ? [{ text: before, kind: "same" }] : [],
      after: after ? [{ text: after, kind: "same" }] : [],
    };
  }
  if (!before) return { before: [], after: [{ text: after, kind: "added" }] };
  if (!after) return { before: [{ text: before, kind: "removed" }], after: [] };

  const beforeTokens = tokenize(before);
  const afterTokens = tokenize(after);
  const { prefixCount, suffixCount } = sharedAffixCounts(beforeTokens, afterTokens);
  const beforeMid = beforeTokens.slice(prefixCount, beforeTokens.length - suffixCount);
  const afterMid = afterTokens.slice(prefixCount, afterTokens.length - suffixCount);
  if (beforeMid.length === 0 || afterMid.length === 0) {
    return {
      before: [{ text: before, kind: "removed" }],
      after: [{ text: after, kind: "added" }],
    };
  }
  const prefix = beforeTokens.slice(0, prefixCount).join("");
  const suffix = beforeTokens.slice(beforeTokens.length - suffixCount).join("");
  return {
    before: segments(prefix, beforeMid.join(""), suffix, "removed"),
    after: segments(prefix, afterMid.join(""), suffix, "added"),
  };
}

function tokenize(text: string): string[] {
  return text.split(/(\s+)/).filter((part) => part.length > 0);
}

function sharedAffixCounts(left: readonly string[], right: readonly string[]): { prefixCount: number; suffixCount: number } {
  let prefixCount = 0;
  const maxPrefix = Math.min(left.length, right.length);
  while (prefixCount < maxPrefix && left[prefixCount] === right[prefixCount]) prefixCount += 1;
  let suffixCount = 0;
  const maxSuffix = Math.min(left.length - prefixCount, right.length - prefixCount);
  while (suffixCount < maxSuffix && left[left.length - 1 - suffixCount] === right[right.length - 1 - suffixCount]) {
    suffixCount += 1;
  }
  return { prefixCount, suffixCount };
}

function segments(
  prefix: string,
  middle: string,
  suffix: string,
  kind: "removed" | "added",
): readonly ChangeHighlightSegment[] {
  const out: ChangeHighlightSegment[] = [];
  if (prefix) out.push({ text: prefix, kind: "same" });
  if (middle) out.push({ text: middle, kind });
  if (suffix) out.push({ text: suffix, kind: "same" });
  return out;
}
