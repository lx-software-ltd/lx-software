import type { Dispatch, SetStateAction } from "react";
import { BOARD_STAFF_DECISION_CLASSES } from "../../lib/contracts/generated";
import type { BoardOverview, BoardSettings } from "../../lib/boardModel";

const MODEL_KINDS = ["chat", "standup", "deepDive", "strategy", "memo"] as const;

const MODEL_LABELS: Record<(typeof MODEL_KINDS)[number], string> = {
  chat: "Chat",
  standup: "Stand-up meetings",
  deepDive: "Deep-dive meetings",
  strategy: "Monday strategy review",
  memo: "Daily memo",
};

function phase2Of(settings: BoardSettings) {
  return {
    minutesPerWeek: settings.phase2?.minutesPerWeek ?? 600,
    headlineFromTemplate: settings.phase2?.headlineFromTemplate ?? false,
    pausedDuties: [...(settings.phase2?.pausedDuties ?? ["target-qualify"])],
    memoMail: settings.phase2?.memoMail ?? false,
    memoModel: settings.phase2?.memoModel ?? false,
    decisionRights: { ...(settings.phase2?.decisionRights ?? {}) },
  };
}

function allowsDo(row: (typeof BOARD_STAFF_DECISION_CLASSES)[number]): boolean {
  return !("immediate" in row) || row.immediate !== false;
}

export function BoardModelFields({
  draft,
  overview,
  setDraft,
}: {
  readonly draft: BoardSettings;
  readonly overview: BoardOverview;
  readonly setDraft: Dispatch<SetStateAction<BoardSettings>>;
}) {
  return (
    <>
      <h3 className="h6 mt-4">Models (OpenRouter slugs)</h3>
      {MODEL_KINDS.map((kind) => (
        <div className="mb-2" key={kind}>
          <label className="form-label small mb-1" htmlFor={`board-model-${kind}`}>
            {MODEL_LABELS[kind]}
          </label>
          <input
            id={`board-model-${kind}`}
            className="form-control form-control-sm"
            value={draft.models[kind] ?? ""}
            placeholder={`default: ${overview.models[kind] ?? ""}`}
            onChange={(ev) => setDraft((current) => ({ ...current, models: { ...current.models, [kind]: ev.target.value } }))}
          />
        </div>
      ))}
      <h3 className="h6 mt-4">Decision rights</h3>
      <p className="form-text">
        Blank keeps today&apos;s hold. Ask waits for your approval and does not build the run, because an unedited
        approval stays off the ramp. Hold keeps at least that class&apos;s own window. Do runs it immediately after ten
        trailing clean actions in 14 days, with a veto rate at or under 2%. A quiet fortnight drops Do until that run is
        met again. One veto of a class that is already running clears that key. A wider right returns when the key is
        eligible. Publish stays on the approval gate, so it has no Do. Code, production has a 0-hour window, so Hold
        leaves it as an approval.
      </p>
      {BOARD_STAFF_DECISION_CLASSES.map((row) => (
        <div className="row g-2 align-items-center mb-2" key={row.id}>
          <label className="col-7 col-form-label col-form-label-sm" htmlFor={`board-right-${row.id}`}>
            {row.title}
          </label>
          <div className="col-5">
            <select
              id={`board-right-${row.id}`}
              className="form-select form-select-sm"
              value={phase2Of(draft).decisionRights[row.id] ?? ""}
              onChange={(ev) =>
                setDraft((current) => {
                  const decisionRights = { ...phase2Of(current).decisionRights };
                  const value = ev.target.value;
                  if (value === "ask" || value === "hold" || (value === "do" && allowsDo(row))) decisionRights[row.id] = value;
                  else delete decisionRights[row.id];
                  return { ...current, phase2: { ...phase2Of(current), decisionRights } };
                })
              }
            >
              <option value="">Today&apos;s rule</option>
              <option value="ask">Ask</option>
              <option value="hold">Hold</option>
              {allowsDo(row) ? <option value="do">Do</option> : null}
            </select>
          </div>
        </div>
      ))}
    </>
  );
}
