/** Last product-database snapshot for a mirrored statement book. */

export type SkippedIncompleteKind = "invoice" | "refund" | "expense";
export type SkippedIncompleteField = "amount" | "currency" | "date";

export type SkippedIncompleteRow = {
  readonly kind: SkippedIncompleteKind;
  readonly id: string;
  readonly label: string;
  readonly missing: readonly SkippedIncompleteField[];
  /** Unpaid issued invoice with no currency: the summary count includes it twice. */
  readonly countedTwice?: boolean;
};

export type MirroredBookSummary = {
  readonly configured: boolean;
  readonly syncedAt: string | null;
  readonly lastAttemptAt: string | null;
  readonly pendingSince: string | null;
  readonly syncError: string | null;
  readonly outstandingByCurrency: Readonly<Record<string, number>>;
  readonly openInvoices: number;
  readonly submittedExpenses: number;
  readonly paidExpenses: number;
  readonly skippedUnsupportedCurrency: number;
  readonly skippedIncomplete: number;
  /** Absent on a snapshot saved before the mirror started naming these rows. */
  readonly skippedIncompleteRows?: readonly SkippedIncompleteRow[];
};

const MISSING_FIELD_WORDS: Readonly<Record<SkippedIncompleteField, string>> = {
  amount: "an amount",
  currency: "a currency",
  date: "a date",
};

export function incompleteRejectBullet(row: SkippedIncompleteRow): string {
  const kind = row.kind === "invoice" ? "Invoice" : row.kind === "expense" ? "Expense" : "Refund";
  const label = row.label.trim();
  const name = label && label !== row.id ? `${label} (${row.id})` : row.id;
  const fields = row.missing.map((field) => MISSING_FIELD_WORDS[field]).filter(Boolean);
  const missing =
    fields.length === 0
      ? "a value"
      : fields.length === 1
        ? fields[0]
        : `${fields.slice(0, -1).join(", ")} and ${fields[fields.length - 1]}`;
  const twice = row.countedTwice
    ? " Counted again in the outstanding total because it is unpaid and has no currency."
    : "";
  return `${kind} ${name}: missing ${missing}.${twice}`;
}

export type MirroredBookSyncResponse = MirroredBookSummary & {
  readonly ok?: boolean;
  readonly queued?: boolean;
  readonly invoked?: boolean;
  readonly requestedAt?: string;
  readonly skipped?: string;
};

export function mirroredSyncIsPending(summary: Pick<MirroredBookSummary, "pendingSince"> | undefined): boolean {
  return Boolean(summary?.pendingSince);
}

const SYNC_WAIT_MS = 120_000;

export function mirroredSyncTimedOut(
  summary: Pick<MirroredBookSummary, "pendingSince"> | undefined,
  nowMs: number = Date.now(),
): boolean {
  const started = Date.parse(summary?.pendingSince ?? "");
  return Number.isFinite(started) && nowMs - started >= SYNC_WAIT_MS;
}
