import { useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminFetchJson } from "../lib/apiAdminClient";
import { assertJobDone, pollJob } from "../lib/pollJob";
import type {
  LinkedInAnalyticsConnection,
  LinkedInCharacter,
  LinkedInConnection,
  LinkedInDraftSettings,
  LinkedInIdea,
  LinkedInOverview,
  LinkedInPlan,
  LinkedInPost,
} from "../lib/linkedinModel";

export const LINKEDIN_KEY = ["linkedin"] as const;
export const LINKEDIN_PLAN_KEY = [...LINKEDIN_KEY, "plan"] as const;
/** Picture bytes. Kept off `LINKEDIN_KEY` so a draft save does not refetch them. */
export const LINKEDIN_BYTES_KEY = ["linkedin-bytes"] as const;

type Job = { jobId: string; status: string; postIds: string[]; error: string };

async function loadJob(jobId: string): Promise<Job> {
  const next = await adminFetchJson<{ job: Job }>(`/v1/admin/lx-software/linkedin/jobs/${jobId}`);
  return next.job;
}

function pendingPollDelay(pendingSince: number): number {
  const age = Date.now() - pendingSince;
  if (age < 20_000) return 3_000;
  if (age < 60_000) return 8_000;
  return 15_000;
}

export function linkedInOverviewQuery() {
  return {
    queryKey: [...LINKEDIN_KEY, "overview"] as const,
    queryFn: () => adminFetchJson<LinkedInOverview>("/v1/admin/lx-software/linkedin"),
  };
}

/** Counts and the next open slot. Lighter than the full LinkedIn overview. */
export function linkedInPlanQuery() {
  return {
    queryKey: LINKEDIN_PLAN_KEY,
    queryFn: () => adminFetchJson<LinkedInPlan>("/v1/admin/lx-software/linkedin?view=plan"),
    refetchOnWindowFocus: true,
  };
}

export function useLinkedIn() {
  const qc = useQueryClient();
  const pendingSince = useRef<number | null>(null);
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: LINKEDIN_KEY });
  };
  const refreshCharacterBytes = () => {
    void qc.invalidateQueries({ queryKey: [...LINKEDIN_BYTES_KEY, "character"] });
  };
  const refreshPostBytes = (postId: string) => {
    void qc.invalidateQueries({ queryKey: [...LINKEDIN_BYTES_KEY, "post", postId] });
  };
  const overview = useQuery(linkedInOverviewQuery());
  const posts = useQuery({
    queryKey: [...LINKEDIN_KEY, "posts"] as const,
    queryFn: () => adminFetchJson<{ items: LinkedInPost[] }>("/v1/admin/lx-software/linkedin/posts"),
    refetchInterval: (query) => {
      const pending =
        query.state.data?.items.some(
          (row) => row.image?.status === "pending" || row.image?.brief?.status === "pending",
        ) ?? false;
      if (!pending) {
        pendingSince.current = null;
        return false;
      }
      if (pendingSince.current === null) pendingSince.current = Date.now();
      return pendingPollDelay(pendingSince.current);
    },
  });
  const ideas = useQuery({
    queryKey: [...LINKEDIN_KEY, "ideas"] as const,
    queryFn: () => adminFetchJson<{ items: LinkedInIdea[] }>("/v1/admin/lx-software/linkedin/ideas"),
  });
  const character = useQuery({
    queryKey: [...LINKEDIN_KEY, "character"] as const,
    queryFn: () => adminFetchJson<LinkedInCharacter>("/v1/admin/lx-software/linkedin/character"),
  });
  const saveSettings = useMutation({
    mutationFn: (body: LinkedInDraftSettings) =>
      adminFetchJson<{ settings: LinkedInDraftSettings }>("/v1/admin/lx-software/linkedin/settings", {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const createPost = useMutation({
    mutationFn: (body: Partial<LinkedInPost>) =>
      adminFetchJson<{ item: LinkedInPost }>("/v1/admin/lx-software/linkedin/posts", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const updatePost = useMutation({
    mutationFn: ({ postId, body }: { postId: string; body: Partial<LinkedInPost> }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}`, {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const starPost = useMutation({
    mutationFn: ({ postId, starred }: { postId: string; starred: boolean }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}`, {
        method: "PUT",
        body: JSON.stringify({ starred }),
      }),
    onMutate: async ({ postId, starred }) => {
      await qc.cancelQueries({ queryKey: [...LINKEDIN_KEY, "posts"] });
      const previous = qc.getQueryData<{ items: LinkedInPost[] }>([...LINKEDIN_KEY, "posts"]);
      if (previous) {
        qc.setQueryData([...LINKEDIN_KEY, "posts"], {
          items: previous.items.map((row) => (row.postId === postId ? { ...row, starred } : row)),
        });
      }
      return { previous };
    },
    onError: (_error, _vars, ctx) => {
      if (ctx?.previous) qc.setQueryData([...LINKEDIN_KEY, "posts"], ctx.previous);
    },
    onSettled: refresh,
  });
  const act = useMutation({
    mutationFn: ({ postId, action, body }: { postId: string; action: string; body?: Record<string, unknown> }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/${action}`, {
        method: "POST",
        body: JSON.stringify(body ?? {}),
      }),
    onSuccess: refresh,
  });
  const markPosted = useMutation({
    mutationFn: ({ postId, url }: { postId: string; url: string }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/mark-posted`, {
        method: "POST",
        body: JSON.stringify({ url }),
      }),
    onSuccess: refresh,
  });
  const createIdea = useMutation({
    mutationFn: (body: { text: string; pillar: string }) =>
      adminFetchJson<{ item: LinkedInIdea }>("/v1/admin/lx-software/linkedin/ideas", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const deleteIdea = useMutation({
    mutationFn: (ideaId: string) =>
      adminFetchJson(`/v1/admin/lx-software/linkedin/ideas/${ideaId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
  const regenerate = useMutation({
    mutationFn: async (postId: string) => {
      const queued = await adminFetchJson<{ job: Job }>(`/v1/admin/lx-software/linkedin/posts/${postId}/regenerate`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      return assertJobDone(await pollJob(queued.job, loadJob));
    },
    onSettled: refresh,
  });
  const connect = useMutation({
    mutationFn: (body: { includeOrganizations: boolean }) =>
      adminFetchJson<{ url: string }>("/v1/admin/lx-software/linkedin/connect", {
        method: "POST",
        body: JSON.stringify(body),
      }),
  });
  const connectAnalytics = useMutation({
    mutationFn: () =>
      adminFetchJson<{ url: string }>("/v1/admin/lx-software/linkedin/analytics/connect", {
        method: "POST",
        body: "{}",
      }),
  });
  const disconnectAnalytics = useMutation({
    mutationFn: () =>
      adminFetchJson<{ analytics: LinkedInAnalyticsConnection }>("/v1/admin/lx-software/linkedin/analytics/disconnect", {
        method: "POST",
        body: "{}",
      }),
    onSuccess: refresh,
  });
  const completeAuth = useMutation({
    mutationFn: (body: { code: string; state: string }) =>
      adminFetchJson<{ connection: LinkedInConnection }>("/v1/admin/lx-software/linkedin/oauth/exchange", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const disconnect = useMutation({
    mutationFn: () => adminFetchJson("/v1/admin/lx-software/linkedin/disconnect", { method: "POST", body: "{}" }),
    onSuccess: refresh,
  });
  const refreshOrganizations = useMutation({
    mutationFn: () =>
      adminFetchJson<{ connection: LinkedInConnection }>("/v1/admin/lx-software/linkedin/connection/refresh", {
        method: "POST",
        body: "{}",
      }),
    onSuccess: refresh,
  });
  const saveConnection = useMutation({
    mutationFn: (body: { channel: string; organizationId: string }) =>
      adminFetchJson<{ connection: LinkedInConnection }>("/v1/admin/lx-software/linkedin/connection", {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    onSuccess: refresh,
  });
  const uploadImage = useMutation({
    mutationFn: ({ postId, contentType, dataBase64 }: { postId: string; contentType: string; dataBase64: string }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/image`, {
        method: "POST",
        body: JSON.stringify({ contentType, dataBase64 }),
      }),
    onSuccess: (_data, { postId }) => {
      refresh();
      refreshPostBytes(postId);
    },
  });
  const deleteImage = useMutation({
    mutationFn: (target: string | { postId: string; mediaId?: string }) => {
      const postId = typeof target === "string" ? target : target.postId;
      const mediaId = typeof target === "string" ? "" : (target.mediaId ?? "");
      const suffix = mediaId ? `?mediaId=${encodeURIComponent(mediaId)}` : "";
      return adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/image${suffix}`, {
        method: "DELETE",
      });
    },
    onSuccess: (_data, target) => {
      refresh();
      refreshPostBytes(typeof target === "string" ? target : target.postId);
    },
  });
  const redrawImage = useMutation({
    mutationFn: ({
      postId,
      scene,
      caption,
      expression,
    }: {
      postId: string;
      scene: string;
      caption: string;
      expression: string;
    }) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/image/regenerate`, {
        method: "POST",
        body: JSON.stringify({ scene, caption, expression }),
      }),
    onSuccess: (_data, { postId }) => {
      refresh();
      refreshPostBytes(postId);
    },
  });
  const rewriteBrief = useMutation({
    mutationFn: (postId: string) =>
      adminFetchJson<{ item: LinkedInPost }>(`/v1/admin/lx-software/linkedin/posts/${postId}/image/brief`, {
        method: "POST",
        body: "{}",
      }),
    onSuccess: refresh,
  });
  const uploadCharacterPhoto = useMutation({
    mutationFn: ({ contentType, dataBase64 }: { contentType: string; dataBase64: string }) =>
      adminFetchJson<LinkedInCharacter>("/v1/admin/lx-software/linkedin/character/photo", {
        method: "POST",
        body: JSON.stringify({ contentType, dataBase64 }),
      }),
    onSuccess: () => {
      refresh();
      refreshCharacterBytes();
    },
  });
  const deleteCharacterPhoto = useMutation({
    mutationFn: () => adminFetchJson<LinkedInCharacter>("/v1/admin/lx-software/linkedin/character/photo", { method: "DELETE" }),
    onSuccess: () => {
      refresh();
      refreshCharacterBytes();
    },
  });
  const drawCharacter = useMutation({
    mutationFn: async () => {
      const queued = await adminFetchJson<{ job: Job }>("/v1/admin/lx-software/linkedin/character/draw", {
        method: "POST",
        body: "{}",
      });
      return assertJobDone(await pollJob(queued.job, loadJob));
    },
    onSettled: () => {
      refresh();
      refreshCharacterBytes();
    },
  });
  const chooseCharacter = useMutation({
    mutationFn: (candidateId: string) =>
      adminFetchJson<LinkedInCharacter>("/v1/admin/lx-software/linkedin/character/choose", {
        method: "POST",
        body: JSON.stringify({ candidateId }),
      }),
    onSuccess: () => {
      refresh();
      refreshCharacterBytes();
    },
  });
  const generate = useMutation({
    mutationFn: async (body: { count?: number; pillar?: string }) => {
      const queued = await adminFetchJson<{ job: Job }>("/v1/admin/lx-software/linkedin/generate", {
        method: "POST",
        body: JSON.stringify(body),
      });
      return assertJobDone(await pollJob(queued.job, loadJob));
    },
    onSettled: refresh,
  });
  return {
    overview,
    posts,
    ideas,
    saveSettings,
    createPost,
    updatePost,
    starPost,
    act,
    markPosted,
    createIdea,
    deleteIdea,
    generate,
    regenerate,
    connect,
    connectAnalytics,
    disconnectAnalytics,
    completeAuth,
    disconnect,
    saveConnection,
    refreshOrganizations,
    uploadImage,
    deleteImage,
    redrawImage,
    rewriteBrief,
    character,
    uploadCharacterPhoto,
    deleteCharacterPhoto,
    drawCharacter,
    chooseCharacter,
  };
}
