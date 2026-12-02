import { useState } from "react";
import { AdminEditorSection } from "../ui";
import {
  CONTENT_PLAN_CHANNELS,
  CONTENT_PLAN_MAX_PER_WEEK,
  CONTENT_PLAN_MAX_PILLARS,
  CONTENT_PLAN_VOICE_MAX,
  cleanContentPlan,
  contentPlanSocialTotal,
  readContentPlan,
  type BoardContentPlan,
  type BoardContentSettings,
  type ContentPlanChannel,
} from "../../lib/boardModel";

export type BoardContentPlanCardProps = {
  readonly content: BoardContentSettings | undefined;
  readonly isSaving: boolean;
  readonly errorMessage?: string | null;
  readonly onSave: (plan: BoardContentPlan) => void;
};

/** Counts and pillars are kept as typed, so a field can be emptied and a new line survives. */
type Draft = {
  readonly perWeek: Readonly<Record<ContentPlanChannel, string>>;
  readonly pillarsText: string;
  readonly voice: string;
};

function draftOf(plan: BoardContentPlan): Draft {
  const { facebook, instagram, instagram_story, seo } = plan.perWeek;
  return {
    perWeek: {
      facebook: String(facebook),
      instagram: String(instagram),
      instagram_story: String(instagram_story),
      seo: String(seo),
    },
    pillarsText: plan.pillars.join("\n"),
    voice: plan.voice,
  };
}

function planOf(draft: Draft): BoardContentPlan {
  const { facebook, instagram, instagram_story, seo } = draft.perWeek;
  return cleanContentPlan({
    perWeek: {
      facebook: Number(facebook),
      instagram: Number(instagram),
      instagram_story: Number(instagram_story),
      seo: Number(seo),
    },
    pillars: draft.pillarsText.split("\n"),
    voice: draft.voice,
  });
}

function plural(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

function weekSummary(plan: BoardContentPlan): string {
  const social = contentPlanSocialTotal(plan);
  if (social === 0 && plan.perWeek.seo === 0) return "Every count is 0. The weekly plan is paused.";
  return `${plural(social, "social post")} a week, and ${plural(plan.perWeek.seo, "article")}.`;
}

export function BoardContentPlanCard({ content, isSaving, errorMessage, onSave }: BoardContentPlanCardProps) {
  const saved = readContentPlan(content);
  const stamp = JSON.stringify(saved);
  const [seenStamp, setSeenStamp] = useState(stamp);
  const [draft, setDraft] = useState<Draft | null>(saved ? draftOf(saved) : null);
  if (stamp !== seenStamp) {
    setSeenStamp(stamp);
    setDraft(saved ? draftOf(saved) : null);
  }
  if (!saved || !draft) return null;

  const plan = planOf(draft);
  const isDirty = JSON.stringify(plan) !== JSON.stringify(cleanContentPlan(saved));
  const hasBlankCount = CONTENT_PLAN_CHANNELS.some(({ key }) => draft.perWeek[key].trim() === "");
  const pillarLines = draft.pillarsText.split("\n").filter((line) => line.trim()).length;

  return (
    <AdminEditorSection
      title="Content plan"
      description="What the board plans each week: how many posts, on which pillars, in what voice. The plan is written on Sunday at 18:00 HKT."
      footer={
        <>
          <button type="button" className="btn btn-primary" disabled={!isDirty || hasBlankCount || isSaving} onClick={() => onSave(plan)}>
            {isSaving ? "Saving…" : "Save content plan"}
          </button>
          {errorMessage ? <span className="small text-danger">{errorMessage}</span> : null}
        </>
      }
    >
      <div className="row g-4">
        <div className="col-12 col-lg-5">
          <h3 className="h6">Posts per week</h3>
          <div className="table-responsive">
            <table className="table table-sm align-middle mb-2">
              <tbody>
                {CONTENT_PLAN_CHANNELS.map(({ key, label }) => (
                  <tr key={key}>
                    <td>
                      <label className="mb-0" htmlFor={`board-content-${key}`}>
                        {label}
                      </label>
                    </td>
                    <td className="text-end" style={{ width: "7rem" }}>
                      <input
                        id={`board-content-${key}`}
                        type="number"
                        min={0}
                        max={CONTENT_PLAN_MAX_PER_WEEK}
                        className="form-control form-control-sm text-end"
                        value={draft.perWeek[key]}
                        onChange={(ev) => setDraft({ ...draft, perWeek: { ...draft.perWeek, [key]: ev.target.value } })}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="form-text">{hasBlankCount ? "Enter a number in every row." : weekSummary(plan)}</div>
        </div>
        <div className="col-12 col-lg-7">
          <label className="form-label h6" htmlFor="board-content-pillars">
            Pillars
          </label>
          <textarea
            id="board-content-pillars"
            className="form-control"
            rows={6}
            value={draft.pillarsText}
            onChange={(ev) => setDraft({ ...draft, pillarsText: ev.target.value })}
          />
          <div className={`form-text mb-3${pillarLines > CONTENT_PLAN_MAX_PILLARS ? " text-danger" : ""}`}>
            {pillarLines > CONTENT_PLAN_MAX_PILLARS
              ? `Only the first ${CONTENT_PLAN_MAX_PILLARS} are saved.`
              : "One per line. Each post is filed under one pillar."}
          </div>
          <label className="form-label h6" htmlFor="board-content-voice">
            Voice
          </label>
          <textarea
            id="board-content-voice"
            className="form-control"
            rows={6}
            maxLength={CONTENT_PLAN_VOICE_MAX}
            value={draft.voice}
            onChange={(ev) => setDraft({ ...draft, voice: ev.target.value })}
          />
          <div className="form-text">
            {draft.voice.length} of {CONTENT_PLAN_VOICE_MAX} characters. The weekly plan quotes this text.
          </div>
        </div>
      </div>
    </AdminEditorSection>
  );
}
