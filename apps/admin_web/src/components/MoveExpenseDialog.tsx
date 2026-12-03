import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AdminDialog } from "./ui";
import { adminFetchJson, getAdminApiErrorMessage } from "../lib/apiAdminClient";
import type { HouseFinanceData, HouseStatementLine } from "../lib/financeModel";
import type { StatementBookKey } from "../lib/financeTypes";
import { keys } from "../lib/queryKeys";
import {
  MOVABLE_EXPENSE_BOOKS,
  STATEMENT_BOOK_DISPLAY_LABEL,
} from "../lib/statementOwners";

type MoveResponse = {
  readonly from: string;
  readonly to: string;
  readonly line: HouseStatementLine;
};

function rememberMove(qc: ReturnType<typeof useQueryClient>, from: StatementBookKey, to: StatementBookKey, line: HouseStatementLine) {
  qc.setQueryData<HouseFinanceData>(keys.book(from), (prev) =>
    prev ? { ...prev, lines: prev.lines.filter((item) => item.id !== line.id) } : prev,
  );
  qc.setQueryData<HouseFinanceData>(keys.book(to), (prev) => {
    if (!prev || prev.lines.some((item) => item.id === line.id)) return prev;
    return { ...prev, lines: [...prev.lines, line] };
  });
}

export function MoveExpenseDialog({
  line,
  bookKey,
  onClose,
}: {
  readonly line: HouseStatementLine | null;
  readonly bookKey: StatementBookKey;
  readonly onClose: () => void;
}) {
  const qc = useQueryClient();
  const destinations = MOVABLE_EXPENSE_BOOKS.filter((key) => key !== bookKey);
  const [target, setTarget] = useState<StatementBookKey>(destinations[0] ?? bookKey);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosen = destinations.includes(target) ? target : destinations[0];

  const close = () => {
    if (busy) return;
    setError(null);
    onClose();
  };

  const move = async () => {
    if (!line || !chosen || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await adminFetchJson<MoveResponse>("/v1/admin/finance/move-expense", {
        method: "POST",
        body: JSON.stringify({ from: bookKey, to: chosen, lineId: line.id }),
      });
      rememberMove(qc, bookKey, chosen, result.line);
      setBusy(false);
      setError(null);
      onClose();
    } catch (err) {
      setBusy(false);
      setError(getAdminApiErrorMessage(err) ?? "Could not move the expense.");
    }
  };

  return (
    <AdminDialog open={line !== null} title="Move expense" onClose={close}>
      <p className="mb-3">
        Move {line ? <strong>{line.description}</strong> : "this expense"} to another project. The date, amounts, and
        attachments stay with the line.
      </p>
      <label className="form-label" htmlFor="move-expense-project">
        Project
      </label>
      <select
        id="move-expense-project"
        className="form-select form-select-sm mb-3"
        value={chosen}
        disabled={busy}
        onChange={(event) => setTarget(event.target.value as StatementBookKey)}
      >
        {destinations.map((key) => (
          <option key={key} value={key}>
            {STATEMENT_BOOK_DISPLAY_LABEL[key]}
          </option>
        ))}
      </select>
      {error ? <p className="text-danger small">{error}</p> : null}
      <button type="button" className="btn btn-sm btn-primary" onClick={() => void move()} disabled={busy || !chosen}>
        {busy ? "Moving…" : "Move"}
      </button>
    </AdminDialog>
  );
}
