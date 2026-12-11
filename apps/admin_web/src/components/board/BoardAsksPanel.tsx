import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { adminFetchJson, getAdminApiErrorMessage } from "../../lib/apiAdminClient";
import { boardAskAnswerPath } from "../../lib/board/paths";
import { BOARD_REVIEW_KEY } from "../../hooks/useBoardReview";

export type ReviewAsk = {
  readonly id: string;
  readonly ask: string;
  readonly line?: string;
  readonly due?: string;
  readonly recommendation?: string;
};

export type ReviewFront = {
  readonly date: string;
  readonly scoreboard?: string;
  readonly openAsks?: readonly ReviewAsk[];
  readonly actionDrops?: readonly { readonly title?: string }[];
  readonly lessonBlocks?: readonly { readonly sentence?: string; readonly proposal?: string }[];
  readonly dutyYield?: Readonly<
    Record<string, { readonly delivered?: number; readonly returned?: number; readonly blocked?: number; readonly spendUsd?: number }>
  >;
};

export function BoardAsksPanel({ review }: { readonly review: ReviewFront }) {
  const asks = review.openAsks ?? [];
  const drops = review.actionDrops ?? [];
  const blocks = review.lessonBlocks ?? [];
  const duties = Object.entries(review.dutyYield ?? {});
  const scoreboard = (review.scoreboard ?? "").trim();
  if (asks.length === 0 && drops.length === 0 && blocks.length === 0 && duties.length === 0 && scoreboard === "") {
    return null;
  }
  return (
    <section className="card" aria-labelledby={scoreboard ? "board-scoreboard-heading" : "board-asks-heading"}>
      <div className="card-body">
        {scoreboard ? (
          <>
            <h2 id="board-scoreboard-heading" className="h6">Scoreboard</h2>
            <ul className="small mb-3">
              {scoreboard.split("\n").filter((line) => line.trim()).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </>
        ) : null}
        <h2 id="board-asks-heading" className="h6">Asks waiting on you</h2>
        {asks.length === 0 ? <p className="small text-muted mb-2">No open asks.</p> : null}
        <ul className="list-unstyled mb-0">
          {asks.map((ask) => (
            <li key={ask.id} className="mb-3">
              <AskRow ask={ask} />
            </li>
          ))}
        </ul>
        {duties.length > 0 ? (
          <p className="small mb-1">
            {duties.map(([duty, row]) => (
              <span key={duty} className="me-3">
                {duty}: delivered {row.delivered ?? 0}, returned {row.returned ?? 0}, blocked {row.blocked ?? 0}, spend USD {row.spendUsd ?? 0}
              </span>
            ))}
          </p>
        ) : null}
        {drops.length > 0 ? (
          <>
            <p className="small text-muted mb-1">Dropped repeats</p>
            <ul className="small text-muted">
              {drops.map((row, index) => (
                <li key={`${row.title ?? "drop"}-${index}`}>{row.title}</li>
              ))}
            </ul>
          </>
        ) : null}
        {blocks.length > 0 ? (
          <p className="small text-muted mb-0">
            {blocks.map((row) => `Blocked: ${row.sentence ?? ""}`).join(" ")}
          </p>
        ) : null}
      </div>
    </section>
  );
}

function AskRow({ ask }: { readonly ask: ReviewAsk }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const answer = useMutation({
    mutationFn: async (value: string) => {
      await adminFetchJson(boardAskAnswerPath(ask.id), {
        method: "POST",
        body: JSON.stringify({ answer: value }),
      });
    },
    onSuccess: () => {
      setText("");
      void qc.invalidateQueries({ queryKey: BOARD_REVIEW_KEY });
    },
  });
  const error = answer.error ? getAdminApiErrorMessage(answer.error) ?? "Could not save the answer." : null;
  const send = (value: string) => {
    const trimmed = value.trim();
    if (trimmed) answer.mutate(trimmed);
  };
  return (
    <div>
      <p className="mb-1">{ask.line || ask.ask}</p>
      {ask.recommendation ? <p className="small text-muted mb-1">Board recommendation: {ask.recommendation}</p> : null}
      <div className="d-flex flex-wrap gap-2 mb-2">
        <button type="button" className="btn btn-sm btn-primary" disabled={answer.isPending} onClick={() => send("yes")}>
          Yes
        </button>
        <button type="button" className="btn btn-sm btn-outline-secondary" disabled={answer.isPending} onClick={() => send("no")}>
          No
        </button>
      </div>
      <form
        className="d-flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          send(text);
        }}
      >
        <label className="visually-hidden" htmlFor={`ask-${ask.id}`}>Answer</label>
        <input
          id={`ask-${ask.id}`}
          className="form-control form-control-sm"
          style={{ maxWidth: "24rem" }}
          value={text}
          placeholder="or a line of text"
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="btn btn-sm btn-outline-primary" disabled={answer.isPending || text.trim() === ""}>
          {answer.isPending ? "Saving…" : "Answer"}
        </button>
      </form>
      {error ? <p className="small text-danger mb-0 mt-1">{error}</p> : null}
    </div>
  );
}
