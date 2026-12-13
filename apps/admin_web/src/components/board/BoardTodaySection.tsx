import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AdminApiError, adminFetchJson, getAdminApiErrorMessage } from "../../lib/apiAdminClient";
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
  const [betDraft, setBetDraft] = useState("");
  const [metric, setMetric] = useState("");
  const [target, setTarget] = useState("");
  const [readOn, setReadOn] = useState("");
  const thesis = draft ?? storedThesis;
  const memoMail = overview.settings.phase2?.memoMail === true;
  const save = useMutation({
    mutationFn: async (body: {
      thesis?: string;
      addBet?: { hypothesis: string; metric: string; target: string; readOn: string };
    }) => {
      const res = await adminFetchJson<{ strategy?: BoardOverview["strategy"] }>(`${BOARD_API_BASE}/settings`, {
        method: "PUT",
        body: JSON.stringify({ strategy: { ...body, version: strategy?.version ?? 0 } }),
      });
      return (
        res.strategy ?? {
          thesis: body.thesis ?? storedThesis,
          bets: strategy?.bets ?? [],
          stopped: [],
          learned: [],
          compact: body.thesis ?? storedThesis,
          version: (strategy?.version ?? 0) + 1,
        }
      );
    },
    onSuccess: (next, variables) => {
      qc.setQueryData<BoardOverview>(BOARD_QUERY_KEY, (prev) => (prev ? { ...prev, strategy: next } : prev));
      if (variables.thesis !== undefined) setDraft(null);
    },
    onError: (err) => {
      if (err instanceof AdminApiError && err.status === 409) {
        void qc.invalidateQueries({ queryKey: BOARD_QUERY_KEY });
      }
    },
  });
  const review = data.review;
  const memo = (review?.memo || "").trim();
  return (
    <div className="d-flex flex-column gap-3">
      <section className="card" aria-label="Today">
        <div className="card-body">
          <h2 className="h6">Today</h2>
          {memo ? (
            <p className="mb-2">{memo}</p>
          ) : (
            <p className="text-muted small mb-2">
              {memoMail ? "No memo yet." : "No memo yet. The digest still goes out at 07:30."}
            </p>
          )}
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
          {strategy?.compact ? <p className="small mb-2">{strategy.compact}</p> : <p className="text-muted small mb-2">No thesis yet.</p>}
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
            onClick={() => save.mutate({ thesis })}
          >
            {save.isPending ? "Saving…" : "Save thesis"}
          </button>
          {save.isError ? <span className="small text-danger ms-2">{getAdminApiErrorMessage(save.error) ?? "Save failed."}</span> : null}
          <label className="form-label small d-block mt-3" htmlFor="board-strategy-bet">Hypothesis</label>
          <input
            id="board-strategy-bet"
            className="form-control form-control-sm"
            value={betDraft}
            placeholder="What we believe"
            onChange={(ev) => setBetDraft(ev.target.value)}
          />
          <label className="form-label small mt-2" htmlFor="board-strategy-metric">Metric</label>
          <input
            id="board-strategy-metric"
            className="form-control form-control-sm"
            value={metric}
            placeholder="searchClicks"
            onChange={(ev) => setMetric(ev.target.value)}
          />
          <label className="form-label small mt-2" htmlFor="board-strategy-target">Target</label>
          <input
            id="board-strategy-target"
            className="form-control form-control-sm"
            value={target}
            onChange={(ev) => setTarget(ev.target.value)}
          />
          <label className="form-label small mt-2" htmlFor="board-strategy-read-on">Read on</label>
          <input
            id="board-strategy-read-on"
            className="form-control form-control-sm"
            type="date"
            value={readOn}
            onChange={(ev) => setReadOn(ev.target.value)}
          />
          <button
            type="button"
            className="btn btn-sm btn-outline-primary mt-2"
            disabled={save.isPending || betDraft.trim() === "" || metric.trim() === "" || target.trim() === ""}
            onClick={() =>
              save.mutate(
                { addBet: { hypothesis: betDraft.trim(), metric: metric.trim(), target: target.trim(), readOn } },
                {
                  onSuccess: () => {
                    setBetDraft("");
                    setMetric("");
                    setTarget("");
                    setReadOn("");
                  },
                },
              )
            }
          >
            Add bet
          </button>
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
