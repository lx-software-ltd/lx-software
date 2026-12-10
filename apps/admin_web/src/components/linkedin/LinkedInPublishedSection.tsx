import { useEffect, useMemo, useState } from "react";
import { useExpandedRecord } from "../../hooks/useExpandedRecord";
import { useLinkedIn } from "../../hooks/useLinkedIn";
import { getAdminApiErrorMessage } from "../../lib/apiAdminClient";
import { formatCount, formatDateTimeHKT } from "../../lib/formatDisplay";
import {
  hookText,
  isLinkedInPostUrl,
  linkedInAnalyticsUrn,
  postUrl,
  type LinkedInMetrics,
  type LinkedInPost,
} from "../../lib/linkedinModel";
import {
  AdminCell,
  AdminDataTable,
  AdminDataTableEmptyRow,
  AdminEditorPanel,
  AdminExpandableRow,
  AdminField,
  AdminFieldGrid,
  AdminRecordTable,
  AdminRowActions,
  ConfirmDialog,
} from "../ui";

const COLUMNS = [
  { key: "hook", header: "Hook" },
  { key: "posted", header: "Posted", priority: "secondary" as const },
  { key: "reach", header: "Reach", priority: "secondary" as const },
  { key: "ops", header: <span className="visually-hidden">Operations</span>, className: "text-end" },
];

const ANALYTICS_URL_HINT = "Analytics reads urn:li:share: or urn:li:ugcPost: in this address on the next pass.";
const ANALYTICS_URL_ERROR = "Paste an address that contains urn:li:share: or urn:li:ugcPost:.";

function countWasRead(metrics: LinkedInMetrics, kind: "reactions" | "comments"): boolean {
  if (kind === "reactions") return Boolean(metrics.reactionReadAt || metrics.engagementReadAt);
  return Boolean(metrics.commentReadAt || metrics.engagementReadAt);
}

function showCount(value: number | null | undefined, read: boolean, channel: string): value is number {
  if (value == null || Number.isNaN(value)) return false;
  if (channel === "page" || read) return true;
  return value !== 0;
}

function reachText(metrics: LinkedInMetrics | null | undefined, channel: string): string {
  if (!metrics || (metrics.unavailable && metrics.reactions === 0 && metrics.comments === 0 && metrics.impressions == null)) {
    return "—";
  }
  const parts: string[] = [];
  if (showCount(metrics.reactions, countWasRead(metrics, "reactions"), channel)) {
    parts.push(`${formatCount(metrics.reactions)} reactions`);
  }
  if (showCount(metrics.comments, countWasRead(metrics, "comments"), channel)) {
    parts.push(`${formatCount(metrics.comments)} comments`);
  }
  if (metrics.impressions != null) parts.push(`${formatCount(metrics.impressions)} impressions`);
  return parts.length ? parts.join(" · ") : "—";
}

function errorText(err: unknown): string | null {
  if (!err) return null;
  return getAdminApiErrorMessage(err) ?? (err instanceof Error ? err.message : "Request failed.");
}

export function LinkedInPublishedSection() {
  const linkedIn = useLinkedIn();
  const posts = useMemo(
    () => (linkedIn.posts.data?.items ?? []).filter((row) => row.status === "published"),
    [linkedIn.posts.data?.items],
  );
  const enabled = linkedIn.overview.data?.enabled ?? false;
  const { expandedId, request, toggle, acceptPending, cancelPending, confirmOpen } = useExpandedRecord("linkedin-posted");
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    if (!expandedId || linkedIn.posts.isLoading || linkedIn.posts.isError) return;
    if (!posts.some((row) => row.postId === expandedId)) request(null, false);
  }, [expandedId, linkedIn.posts.isLoading, linkedIn.posts.isError, posts, request]);

  return (
    <>
      <AdminRecordTable label="Posted on LinkedIn">
        <AdminDataTable columns={COLUMNS} bare>
          {posts.length === 0 ? (
            <AdminDataTableEmptyRow colSpan={COLUMNS.length} message="Nothing posted yet." />
          ) : (
            posts.map((row) => (
              <PostedRow
                key={row.postId}
                post={row}
                enabled={enabled}
                expanded={expandedId === row.postId}
                saving={linkedIn.markPosted.isPending}
                error={errorText(linkedIn.markPosted.error)}
                onDirty={setDirty}
                onToggle={() => toggle(row.postId, dirty, () => setDirty(false), () => setDirty(false))}
                onUpdate={() => {
                  if (expandedId !== row.postId) request(row.postId, dirty);
                }}
                onSave={async (url) => {
                  await linkedIn.markPosted.mutateAsync({ postId: row.postId, url });
                  setDirty(false);
                  request(null, false);
                }}
              />
            ))
          )}
        </AdminDataTable>
      </AdminRecordTable>
      <ConfirmDialog
        open={confirmOpen}
        title="Discard unsaved edits?"
        body="This LinkedIn URL has unsaved changes."
        confirmLabel="Discard"
        cancelLabel="Keep editing"
        onCancel={cancelPending}
        onConfirm={acceptPending}
      />
    </>
  );
}

function PostedRow({
  post,
  enabled,
  expanded,
  saving,
  error,
  onDirty,
  onToggle,
  onUpdate,
  onSave,
}: {
  readonly post: LinkedInPost;
  readonly enabled: boolean;
  readonly expanded: boolean;
  readonly saving: boolean;
  readonly error: string | null;
  readonly onDirty: (dirty: boolean) => void;
  readonly onToggle: () => void;
  readonly onUpdate: () => void;
  readonly onSave: (url: string) => Promise<void>;
}) {
  const url = postUrl(post);
  const when = post.manual?.postedAt || post.platform?.publishedAt || post.updatedAt || "";
  return (
    <AdminExpandableRow
      colSpan={COLUMNS.length}
      expanded={expanded}
      onToggle={onToggle}
      editor={
        <PostedUrlEditor post={post} enabled={enabled} saving={saving} error={error} onDirty={onDirty} onSave={onSave} />
      }
    >
      <AdminCell column="hook">{hookText(post.body) || "Untitled"}</AdminCell>
      <AdminCell column="posted">{when ? formatDateTimeHKT(when) : "—"}</AdminCell>
      <AdminCell column="reach">{reachText(post.metrics, post.channel)}</AdminCell>
      <AdminCell column="ops" className="text-end">
        <AdminRowActions
          actions={[
            {
              id: "open",
              label: "Open on LinkedIn",
              iconClassName: "bi-box-arrow-up-right",
              hidden: !url,
              onClick: () => window.open(url, "_blank", "noopener,noreferrer"),
            },
            {
              id: "copy",
              label: "Copy URL",
              iconClassName: "bi-clipboard",
              hidden: !url,
              onClick: () => void navigator.clipboard.writeText(url),
            },
            {
              id: "update-url",
              label: "Update LinkedIn URL",
              iconClassName: "bi-link-45deg",
              hidden: !enabled,
              onClick: onUpdate,
            },
          ]}
        />
      </AdminCell>
    </AdminExpandableRow>
  );
}

(PostedRow as { recordGroup?: boolean }).recordGroup = true;

function PostedUrlEditor({
  post,
  enabled,
  saving,
  error,
  onDirty,
  onSave,
}: {
  readonly post: LinkedInPost;
  readonly enabled: boolean;
  readonly saving: boolean;
  readonly error: string | null;
  readonly onDirty: (dirty: boolean) => void;
  readonly onSave: (url: string) => Promise<void>;
}) {
  const saved = postUrl(post);
  const [url, setUrl] = useState(saved);
  const [localError, setLocalError] = useState<string | null>(null);
  const dirty = url.trim() !== saved;
  const formId = `linkedin-posted-${post.postId}`;

  useEffect(() => {
    onDirty(dirty);
  }, [dirty, onDirty]);

  return (
    <AdminEditorPanel
      formId={formId}
      error={localError ?? error}
      submitLabel="Update URL"
      isSaving={saving}
      disabled={!enabled || !dirty}
      onSubmit={(event) => {
        event.preventDefault();
        if (!enabled || !dirty) return;
        const link = url.trim();
        if (!isLinkedInPostUrl(link)) {
          setLocalError("Paste the linkedin.com URL of the live post.");
          return;
        }
        if (!linkedInAnalyticsUrn(link)) {
          setLocalError(ANALYTICS_URL_ERROR);
          return;
        }
        setLocalError(null);
        void onSave(link);
      }}
    >
      <AdminFieldGrid columns={1}>
        <AdminField label="LinkedIn URL" htmlFor={`${formId}-url`}>
          <input
            id={`${formId}-url`}
            className="form-control"
            value={url}
            placeholder="https://www.linkedin.com/feed/update/urn:li:share:…"
            onChange={(event) => setUrl(event.target.value)}
          />
          <p className="form-text mb-0">{ANALYTICS_URL_HINT}</p>
        </AdminField>
      </AdminFieldGrid>
    </AdminEditorPanel>
  );
}
