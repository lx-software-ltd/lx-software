import type { BoardSettings } from "../boardModel";

export function phase2Of(settings: BoardSettings) {
  return {
    minutesPerWeek: settings.phase2?.minutesPerWeek ?? 600,
    headlineFromTemplate: settings.phase2?.headlineFromTemplate ?? false,
    pausedDuties: [...(settings.phase2?.pausedDuties ?? ["target-qualify"])],
    memoMail: settings.phase2?.memoMail ?? false,
    memoModel: settings.phase2?.memoModel ?? false,
    decisionRights: { ...(settings.phase2?.decisionRights ?? {}) },
  };
}
