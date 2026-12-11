import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { adminFetchJson, getAdminApiErrorMessage } from "../../lib/apiAdminClient";
import { BOARD_API_BASE } from "../../lib/board/paths";
import { BOARD_QUERY_KEY } from "../../hooks/useBoard";
import { useBoardReview } from "../../hooks/useBoardReview";
import type { BoardOverview } from "../../lib/boardModel";
import { BoardAsksPanel } from "./BoardAsksPanel";

export function BoardTodaySection({
  overview,
  onOpenReview,
}: {
  readonly overview: BoardOverview;
  readonly onOpenReview: () => void;
}) {
  const data = useBoardReview(true);
  const qc = useQueryClient();
  const strategy = overview.strategy;
  const storedThesis = strategy?.thesis ?? "";
  const [draft, setDraft] = useState<string | null>(null);
  const thesis = draft ?? storedThesis;
  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        thesis,
        bets: [...(strategy?.bets ?? [])],
        stopped: [...(strategy?.stopped ?? [])],
        learned: [...(strategy?.learned ?? [])],
      };
      const res = await adminFetchJson<{ strategy?: BoardOverview["strategy"] }>(`${BOARD_API_BASE}/settings`, {
        method: "PUT",
        body: JSON.stringify({ strategy: payload }),
      });
      return res.strategy ?? { ...payload, compact: thesis };
    },
    onSuccess: (next) => {
      qc.setQueryData<BoardOverview>(BOARD_QUERY_KEY, (prev) => (prev ? { ...prev, strategy: next } : prev));
      setDraft(null);
    },
  });
  const review = data.review;
  const memo = (review?.memo || "").trim();
  return (
    <div className="d-flex flex-column gap-3">
      <section className="card" aria-label="Today">
        <div className="card-body">
          <h2 className="h6">Today</h2>
          {memo ? <p className="mb-2">{memo}</p> : <p className="text-muted small mb-2">No memo yet. The digest still goes out at 07:30.</p>}
          <p className="small mb-0">
            <button type="button" className="btn btn-link btn-sm p-0" onClick={onOpenReview}>
              Open the daily review
            </button>
          </p>
        </div>
      </section>
      {review ? <BoardAsksPanel review={review} /> : null}
      <section className="card" aria-label="Strategy">
        <div className="card-body">
          <h2 className="h6">Strategy</h2>
          {strategy?.compact ? <p className="small mb-2">{strategy.compact}</p> : <p className="text-muted small mb-2">No thesis yet. The weekly review writes the first one.</p>}
          <label className="form-label small" htmlFor="board-strategy-thesis">Thesis</label>
          <textarea
            id="board-strategy-thesis"
            className="form-control form-control-sm"
            rows={3}
            value={thesis}
            onChange={(ev) => setDraft(ev.target.value)}
          />
          <button
            type="button"
            className="btn btn-sm btn-primary mt-2"
            disabled={save.isPending || thesis === storedThesis}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saving…" : "Save thesis"}
          </button>
          {save.isError ? <span className="small text-danger ms-2">{getAdminApiErrorMessage(save.error) ?? "Save failed."}</span> : null}
          {(strategy?.bets ?? []).length > 0 ? (
            <ul className="small mt-3 mb-0">
              {(strategy?.bets ?? []).map((bet) => (
                <li key={bet.id}>{bet.hypothesis}{bet.result ? ` — ${bet.result}` : ""}</li>
              ))}
            </ul>
          ) : null}
        </div>
      </section>
    </div>
  );
}
