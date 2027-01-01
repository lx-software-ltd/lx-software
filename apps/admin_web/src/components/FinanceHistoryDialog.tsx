import { financeHistoryValue, type FinanceHistorySheet } from "../lib/financeHistory";
import { useFinanceRecordHistory } from "../hooks/useFinanceHistory";
import { getAdminApiErrorMessage } from "../lib/apiAdminClient";
import { AdminDialog, DateTimeDisplay, MoneyAmount } from "./ui";

export type FinanceHistoryDialogProps = {
  readonly open: boolean;
  readonly sheet: FinanceHistorySheet;
  readonly recordId: string;
  readonly title: string;
  readonly onClose: () => void;
};

export function FinanceHistoryDialog({
  open,
  sheet,
  recordId,
  title,
  onClose,
}: FinanceHistoryDialogProps) {
  const query = useFinanceRecordHistory(sheet, recordId, open);
  const items = query.data ?? [];

  return (
    <AdminDialog open={open} title="History" onClose={onClose}>
      <p className="small text-muted mb-3">{title}</p>
      {query.isPending ? <p className="small mb-0">Loading history…</p> : null}
      {query.isError ? (
        <p className="small text-danger mb-0" role="alert">
          {getAdminApiErrorMessage(query.error)}
        </p>
      ) : null}
      {query.isSuccess && items.length === 0 ? (
        <p className="small mb-0">No history records for this field.</p>
      ) : null}
      {query.isSuccess && items.length > 0 ? (
        <table className="table table-sm mb-0">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col" className="text-end">
                Historical value
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => {
              const value = financeHistoryValue(sheet, item);
              return (
                <tr key={`${item.revision}-${item.recordId}-${item.changedAt}`}>
                  <td>
                    <DateTimeDisplay iso={item.changedAt} />
                  </td>
                  <td className="text-end">
                    {value ? <MoneyAmount amount={value.amount} currency={value.currency} /> : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : null}
    </AdminDialog>
  );
}
