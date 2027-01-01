import { useState } from "react";
import {
  financeDeletedHistoryRecords,
  type FinanceHistorySheet,
} from "../lib/financeHistory";
import { useFinanceSheetHistory } from "../hooks/useFinanceHistory";
import { getAdminApiErrorMessage } from "../lib/apiAdminClient";
import { FinanceHistoryDialog } from "./FinanceHistoryDialog";

export type FinanceDeletedHistoryProps = {
  readonly sheet: FinanceHistorySheet;
};

export function FinanceDeletedHistory({ sheet }: FinanceDeletedHistoryProps) {
  const [open, setOpen] = useState(false);
  const [record, setRecord] = useState<{ recordId: string; title: string } | null>(null);
  const history = useFinanceSheetHistory(sheet, open);
  const deleted = financeDeletedHistoryRecords(history.data ?? []);

  return (
    <div className="mt-3">
      <button
        type="button"
        className="btn btn-sm btn-outline-secondary"
        onClick={() => setOpen((current) => !current)}
      >
        Deleted records
      </button>
      {open && history.isFetching ? <p className="small mt-2 mb-0">Loading deleted records…</p> : null}
      {open && history.isError ? (
        <p className="small text-danger mt-2 mb-0" role="alert">
          {getAdminApiErrorMessage(history.error)}
        </p>
      ) : null}
      {open && history.isSuccess && !history.isFetching && deleted.length === 0 ? (
        <p className="small text-muted mt-2 mb-0">No deleted records on this sheet.</p>
      ) : null}
      {open && history.isSuccess && !history.isFetching && deleted.length > 0 ? (
        <ul className="list-unstyled small mt-2 mb-0">
          {deleted.map((item) => (
            <li key={item.recordId}>
              <button
                type="button"
                className="btn btn-link btn-sm p-0"
                onClick={() => setRecord(item)}
              >
                Show history for {item.title}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {record ? (
        <FinanceHistoryDialog
          open
          sheet={sheet}
          recordId={record.recordId}
          title={record.title}
          onClose={() => setRecord(null)}
        />
      ) : null}
    </div>
  );
}
