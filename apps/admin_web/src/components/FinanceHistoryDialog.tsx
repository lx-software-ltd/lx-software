import {
  financeHistoryChange,
  financeHistoryDate,
  financeHistoryValue,
  type FinanceHistorySheet,
} from "../lib/financeHistory";
import { useFinanceRecordHistory } from "../hooks/useFinanceHistory";
import { getAdminApiErrorMessage } from "../lib/apiAdminClient";
import { AdminDialog, MoneyAmount } from "./ui";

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
  const waiting = query.isFetching;

  return (
    <AdminDialog open={open} title="History" onClose={onClose}>
      <p className="small text-muted mb-3">{title}</p>
      {waiting ? <p className="small mb-0">Loading history…</p> : null}
      {!waiting && query.isError ? (
        <p className="small text-danger mb-0" role="alert">
          {getAdminApiErrorMessage(query.error)}
        </p>
      ) : null}
      {!waiting && query.isSuccess && items.length === 0 ? (
        <p className="small mb-0">No history records for this field.</p>
      ) : null}
      {!waiting && query.isSuccess && items.length > 0 ? (
        <table className="table table-sm mb-0">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Change</th>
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
                  <td className="small">{financeHistoryDate(item.changedAt)}</td>
                  <td className="small">{financeHistoryChange(item)}</td>
                  <td className="text-end">
                    {value ? (
                      <>
                        <MoneyAmount amount={value.amount} currency={value.currency} />
                        {value.note ? <div className="small text-muted">{value.note}</div> : null}
                      </>
                    ) : (
                      "—"
                    )}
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
