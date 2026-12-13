import type { Dispatch, SetStateAction } from "react";
import type { BoardOverview, BoardSettings } from "../../lib/boardModel";

const MODEL_KINDS = ["chat", "standup", "deepDive", "strategy", "memo"] as const;

const MODEL_LABELS: Record<(typeof MODEL_KINDS)[number], string> = {
  chat: "Chat",
  standup: "Stand-up meetings",
  deepDive: "Deep-dive meetings",
  strategy: "Monday strategy review",
  memo: "Daily memo",
};

const DECISION_CLASSES = [
  ["cold_outreach", "Cold outreach"],
  ["outbound_known", "Known outbound"],
  ["inbound_reply", "Inbound reply"],
  ["publish", "Publish"],
  ["spend", "Spend"],
  ["code_staging", "Code, staging"],
  ["code_production", "Code, production"],
  ["code_close", "Code, close"],
  ["catalog_import", "Listing import"],
] as const;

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
      <p className="form-text">Blank keeps today&apos;s hold. Do runs the class immediately. One veto sends a promoted class back.</p>
      {DECISION_CLASSES.map(([key, label]) => (
        <div className="row g-2 align-items-center mb-2" key={key}>
          <label className="col-7 col-form-label col-form-label-sm" htmlFor={`board-right-${key}`}>
            {label}
          </label>
          <div className="col-5">
            <select
              id={`board-right-${key}`}
              className="form-select form-select-sm"
              value={phase2Of(draft).decisionRights[key] ?? ""}
              onChange={(ev) =>
                setDraft((current) => {
                  const decisionRights = { ...phase2Of(current).decisionRights };
                  const value = ev.target.value;
                  if (value === "do" || value === "hold" || value === "ask") decisionRights[key] = value;
                  else delete decisionRights[key];
                  return { ...current, phase2: { ...phase2Of(current), decisionRights } };
                })
              }
            >
              <option value="">Today&apos;s rule</option>
              <option value="ask">Ask</option>
              <option value="hold">Hold</option>
              <option value="do">Do</option>
            </select>
          </div>
        </div>
      ))}
    </>
  );
}
