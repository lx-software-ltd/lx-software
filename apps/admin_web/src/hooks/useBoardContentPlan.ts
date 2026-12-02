import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { contentPlanPatch, type BoardContentPlan, type BoardContentSettings } from "../lib/boardModel";
import { saveSettingsMutationOptions } from "./useBoard";

export type ContentPlanSave = {
  readonly content: BoardContentSettings;
  readonly plan: BoardContentPlan;
};

/** Saves through `PUT /settings`, which only the owner may call. */
export function contentPlanSaveMutationOptions(qc: QueryClient) {
  const settings = saveSettingsMutationOptions(qc);
  return {
    mutationFn: ({ content, plan }: ContentPlanSave) => settings.mutationFn(contentPlanPatch(content, plan)),
    onSuccess: settings.onSuccess,
  };
}

/** Its own mutation, so a content plan save does not show as busy on the Settings card. */
export function useBoardContentPlan() {
  const qc = useQueryClient();
  const save = useMutation(contentPlanSaveMutationOptions(qc));
  return { save };
}
