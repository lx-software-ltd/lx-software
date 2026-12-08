import { useQuery } from "@tanstack/react-query";
import { DateTimeDisplay } from "../ui";
import { BOARD_CONTENT_KEY } from "../../hooks/useBoardContent";
import { adminFetchJson } from "../../lib/apiAdminClient";
import {
  boardContentCreativePath,
  creativeView,
  socialChannelLabel,
  socialSlotPassed,
  type BoardCreativeResponse,
  type BoardSocialPreview,
} from "../../lib/boardModel";

/** Presigned creative links last an hour; refetch well before that. */
const CREATIVE_STALE_MS = 30 * 60 * 1000;
/** Instagram takes at most ten pictures in one post. */
const CAROUSEL_SHOWN = 10;
const LANGUAGE_CARDS_SHOWN = 4;

function Creative({ contentId, index, label }: { readonly contentId: string; readonly index: number; readonly label: string }) {
  const query = useQuery({
    queryKey: [...BOARD_CONTENT_KEY, "creative", contentId, index],
    queryFn: () => adminFetchJson<BoardCreativeResponse>(boardContentCreativePath(contentId, index)),
    staleTime: CREATIVE_STALE_MS,
  });
  if (query.isError) return <div className="small text-danger board-social-creative-missing">The picture could not be loaded.</div>;
  const view = creativeView(query.data);
  if (view.kind === "image") {
    return (
      <a href={view.openHref} target="_blank" rel="noopener noreferrer" title="Open at full size">
        <img src={view.src} alt={label} className="rounded border board-social-creative" />
      </a>
    );
  }
  // Navigation is allowed. Painting the presigned URL is not.
  if (view.kind === "link") {
    return (
      <a href={view.href} target="_blank" rel="noopener noreferrer" className="small">
        Open the picture
      </a>
    );
  }
  if (view.kind === "pending") return <div className="small text-muted board-social-creative-missing">Loading the picture…</div>;
  return <div className="small text-danger board-social-creative-missing">The picture could not be loaded.</div>;
}

export type BoardSocialPostPreviewProps = {
  readonly preview: BoardSocialPreview;
  /** Pending approvals say what approving will do; decided rows and holds only show the slot. */
  readonly isPending?: boolean;
  readonly nowMs: number;
};

/** The post as it would go out: the pictures, the caption, the channel and the slot. */
export function BoardSocialPostPreview({ preview, isPending = false, nowMs }: BoardSocialPostPreviewProps) {
  const channel = socialChannelLabel(preview.channel);
  const isPassed = socialSlotPassed(preview.slotAt, nowMs);
  const isCarousel = preview.carousel === true && preview.creativeCount > 1;
  const count = Math.max(0, Math.min(preview.creativeCount, isCarousel ? CAROUSEL_SHOWN : LANGUAGE_CARDS_SHOWN));
  const noun = isCarousel ? "slide" : "picture";
  return (
    <div className="border rounded bg-body-tertiary p-2 small board-social-preview">
      <div className={`d-flex flex-column gap-3 ${isCarousel ? "" : "flex-md-row"}`}>
        {count > 0 ? (
          <div className={`d-flex gap-2 align-items-start ${isCarousel ? "flex-wrap board-social-slides" : "flex-shrink-0"}`}>
            {Array.from({ length: count }, (_, index) => (
              <div key={index}>
                <Creative
                  contentId={preview.contentId}
                  index={index}
                  label={count > 1 ? `${channel} ${noun} ${index + 1} of ${count}` : `${channel} picture`}
                />
                {isCarousel ? <div className="text-muted text-center mt-1">{index + 1}</div> : null}
              </div>
            ))}
          </div>
        ) : (
          <div className="text-warning-emphasis">This item has no picture yet. Re-render it in Content before approving.</div>
        )}
        <div className="min-w-0 flex-grow-1">
          <div className="d-flex flex-wrap align-items-center gap-2">
            <span className="badge text-bg-dark">{channel}</span>
            {preview.pillar ? <span className="text-muted">{preview.pillar}</span> : null}
          </div>
          <div className="mt-1">
            {preview.slotAt ? (
              <>
                <span className="text-muted">Slot </span>
                <DateTimeDisplay iso={preview.slotAt} />
              </>
            ) : (
              <span className="text-muted">No slot</span>
            )}
            {isPending ? (
              <span className={`ms-2 ${isPassed ? "text-warning-emphasis" : "text-muted"}`}>
                {isPassed ? "The slot has passed. Approving publishes it now." : "Approving schedules it for the slot. Nothing goes out before you approve."}
              </span>
            ) : null}
          </div>
          <pre className="mb-0 mt-2 board-mail-body">{preview.caption || "(no caption)"}</pre>
          {isCarousel ? (
            <div className="text-muted mt-1">
              All {preview.creativeCount} pictures are posted as one carousel, in this order.
              {preview.creativeCount > count ? ` The first ${count} are shown.` : ""}
            </div>
          ) : null}
          {!isCarousel && count > 1 ? (
            <div className="text-muted mt-1">Only the first picture is posted. The second is the Chinese card.</div>
          ) : null}
          {preview.linkPath ? <div className="text-muted mt-1">Links to {preview.linkPath}</div> : null}
        </div>
      </div>
    </div>
  );
}
