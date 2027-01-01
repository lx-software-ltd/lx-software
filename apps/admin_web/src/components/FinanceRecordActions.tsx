import { useRef, useState } from "react";
import { financeHistoryWorthShowing, type FinanceHistorySheet } from "../lib/financeHistory";
import { useFinanceRecordHistory } from "../hooks/useFinanceHistory";
import { AdminRowActions, type AdminRowAction } from "./ui";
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
  readonly extraActions?: readonly AdminRowAction[];
  readonly actionsDisabled?: boolean;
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
  extraActions = [],
  actionsDisabled = false,
}: FinanceRecordActionsProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [menuOpened, setMenuOpened] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const history = useFinanceRecordHistory(sheet, recordId, menuOpened || historyOpen);
  const hasHistory = history.isError || financeHistoryWorthShowing(history.data ?? []);

  const closeHistory = () => {
    setHistoryOpen(false);
    queueMicrotask(() => {
      rootRef.current?.querySelector<HTMLButtonElement>(".admin-kebab")?.focus();
    });
  };

  return (
    <div ref={rootRef} className="text-start" onClick={(event) => event.stopPropagation()}>
      <AdminRowActions
        onMenuOpen={() => setMenuOpened(true)}
        actions={[
          {
            id: "edit",
            label: editLabel,
            iconClassName: "bi bi-pencil",
            disabled: actionsDisabled,
            onClick: onEdit,
          },
          ...extraActions.map((action) => ({
            ...action,
            disabled: actionsDisabled || action.disabled,
          })),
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
            disabled: actionsDisabled,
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
          onClose={closeHistory}
        />
      ) : null}
    </div>
  );
}
