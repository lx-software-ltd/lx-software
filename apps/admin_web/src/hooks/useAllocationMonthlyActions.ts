import { useState } from "react";
import { formatMoneyAmount } from "../lib/formatDisplay";
import {
  allocationMonthlyActionKind,
  allocationMonthlyActionMenu,
  allocationRecordIncomeMonthlyValue,
  applyAllocationMonthlyAction,
  undoAllocationMonthlyAction,
  type FinanceAllocationRecord,
} from "../lib/financeModel";
import type { AdminRowAction } from "../components/ui";

type MonthlyUndo = {
  readonly expenseId: string;
  readonly previousAmount: number;
  readonly previousMonth: string | undefined;
  readonly nextAmount: number;
};

type PendingMonthly = {
  readonly expenseId: string;
  readonly label: string;
  readonly body: string;
};

export function useAllocationMonthlyActions(options: {
  readonly records: readonly FinanceAllocationRecord[];
  readonly onPatch: (
    patch: (prev: readonly FinanceAllocationRecord[]) => FinanceAllocationRecord[],
  ) => void;
  readonly editorOpen: boolean;
  readonly requestClose: (commit: () => void) => void;
}) {
  const { records, onPatch, editorOpen, requestClose } = options;
  const [pending, setPending] = useState<PendingMonthly | null>(null);
  const [undo, setUndo] = useState<MonthlyUndo | null>(null);

  function begin(record: FinanceAllocationRecord) {
    const menu = allocationMonthlyActionMenu(record);
    const kind = allocationMonthlyActionKind(record);
    if (!menu || !kind) return;
    const monthly =
      kind === "remove-income"
        ? allocationRecordIncomeMonthlyValue(record)
        : record.monthlyAmount;
    const nextAmount =
      kind === "remove-income"
        ? record.accumulatedAmount - monthly
        : record.accumulatedAmount + monthly;
    const verb = kind === "remove-income" ? "Remove" : "Add";
    const open = () =>
      setPending({
        expenseId: record.expenseId,
        label: menu.label,
        body: `${verb} ${formatMoneyAmount(monthly, record.currency)} ${
          kind === "remove-income" ? "from" : "to"
        } ${record.description || "this allocation"}? The accumulated amount becomes ${formatMoneyAmount(nextAmount, record.currency)}.`,
      });
    if (editorOpen) requestClose(open);
    else open();
  }

  function confirm() {
    if (!pending) return;
    const current = records.find((record) => record.expenseId === pending.expenseId);
    setPending(null);
    if (!current) return;
    const next = applyAllocationMonthlyAction(records, current.expenseId);
    const updated = next.find((record) => record.expenseId === current.expenseId);
    if (!updated || updated.accumulatedAmount === current.accumulatedAmount) return;
    setUndo({
      expenseId: current.expenseId,
      previousAmount: current.accumulatedAmount,
      previousMonth: current.monthlyAppliedMonth,
      nextAmount: updated.accumulatedAmount,
    });
    onPatch((prev) => applyAllocationMonthlyAction(prev, current.expenseId));
  }

  function extraActions(record: FinanceAllocationRecord): AdminRowAction[] {
    const actions: AdminRowAction[] = [];
    const menu = allocationMonthlyActionMenu(record);
    if (menu) {
      actions.push({
        ...menu,
        onClick: () => begin(record),
      });
    }
    if (
      undo &&
      undo.expenseId === record.expenseId &&
      record.accumulatedAmount === undo.nextAmount
    ) {
      actions.push({
        id: "undo-monthly",
        label: "Undo monthly amount",
        iconClassName: "bi bi-arrow-counterclockwise",
        onClick: () => {
          const snapshot = undo;
          setUndo(null);
          onPatch((prev) =>
            undoAllocationMonthlyAction(
              prev,
              snapshot.expenseId,
              snapshot.previousAmount,
              snapshot.previousMonth,
            ),
          );
        },
      });
    }
    return actions;
  }

  return {
    pending,
    extraActions,
    confirm,
    cancel: () => setPending(null),
  };
}
