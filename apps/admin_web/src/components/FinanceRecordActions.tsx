import { useState } from "react";
import type { FinanceHistorySheet } from "../lib/financeHistory";
import { useFinanceHistoryIndex } from "../hooks/useFinanceHistory";
import { AdminRowActions } from "./ui";
import { FinanceHistoryDialog } from "./FinanceHistoryDialog";

export type FinanceRecordActionsProps = {
  readonly sheet: FinanceHistorySheet;
  readonly recordId: string;
  readonly title: string;
  readonly onEdit: () => void;
  readonly onDelete: () => void;
  readonly editLabel?: string;
  readonly deleteLabel?: string;
  readonly deleteHidden?: boolean;
};

export function FinanceRecordActions({
  sheet,
  recordId,
  title,
  onEdit,
  onDelete,
  editLabel = "Edit record",
  deleteLabel = "Delete record",
  deleteHidden = false,
}: FinanceRecordActionsProps) {
  const history = useFinanceHistoryIndex(sheet);
  const [historyOpen, setHistoryOpen] = useState(false);
  const hasHistory = history.recordIds.has(recordId);

  return (
    <div
      className="text-start"
      onClick={(event) => event.stopPropagation()}
    >
      <AdminRowActions
        actions={[
          {
            id: "edit",
            label: editLabel,
            iconClassName: "bi bi-pencil",
            onClick: onEdit,
          },
          {
            id: "history",
            label: "Show history",
            iconClassName: "bi bi-clock-history",
            hidden: !hasHistory,
            onClick: () => setHistoryOpen(true),
          },
          {
            id: "delete",
            label: deleteLabel,
            iconClassName: "bi bi-trash",
            danger: true,
            hidden: deleteHidden,
            onClick: onDelete,
          },
        ]}
      />
      {historyOpen ? (
        <FinanceHistoryDialog
          open
          sheet={sheet}
          recordId={recordId}
          title={title}
          onClose={() => setHistoryOpen(false)}
        />
      ) : null}
    </div>
  );
}
