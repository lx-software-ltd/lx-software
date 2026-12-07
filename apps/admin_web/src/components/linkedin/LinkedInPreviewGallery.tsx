import { useEffect, useRef, useState, type PointerEvent, type KeyboardEvent } from "react";
import { LinkedInPostPicture } from "./LinkedInPostPicture";

export type PreviewSlide = {
  readonly mediaId: string;
  readonly alt: string;
  readonly version: string;
  readonly contentType: string;
};

const SWIPE_PX = 48;

function slideId(slide: PreviewSlide): string {
  return slide.mediaId || "primary";
}

/**
 * LinkedIn's picture post: two side by side, three with one large tile,
 * four in a grid, and anything further behind +N on the fourth. Opening a
 * picture keeps previous and next in place.
 */
export function LinkedInPreviewGallery({
  postId,
  slides,
}: {
  readonly postId: string;
  readonly slides: readonly PreviewSlide[];
}) {
  const [openId, setOpenId] = useState<string | null>(null);
  const open = slides.some((slide) => slideId(slide) === openId) ? openId : null;
  if (openId && open !== openId) setOpenId(null);
  if (open) {
    return <PictureViewer postId={postId} slides={slides} openId={open} onClose={() => setOpenId(null)} onOpen={setOpenId} />;
  }
  return <PictureCollage slides={slides} postId={postId} onOpen={setOpenId} />;
}

function PictureCollage({
  postId,
  slides,
  onOpen,
}: {
  readonly postId: string;
  readonly slides: readonly PreviewSlide[];
  readonly onOpen: (id: string) => void;
}) {
  const shown = slides.length > 4 ? slides.slice(0, 4) : slides;
  const more = slides.length - shown.length;
  return (
    <div className="linkedin-preview-grid" data-count={shown.length} role="group" aria-label="Post pictures">
      {shown.map((slide, index) => {
        const extra = more > 0 && index === shown.length - 1 ? more : 0;
        const label = extra > 0 ? `Picture ${index + 1}, ${extra} more` : `Picture ${index + 1}`;
        return (
          <button key={slideId(slide)} type="button" className="linkedin-preview-tile" aria-label={label} onClick={() => onOpen(slideId(slide))}>
            <LinkedInPostPicture
              postId={postId}
              mediaId={slide.mediaId}
              alt={slide.alt}
              version={slide.version}
              bare
            />
            {extra > 0 ? <span className="linkedin-preview-more" aria-hidden="true">+{extra}</span> : null}
          </button>
        );
      })}
    </div>
  );
}

function PictureViewer({
  postId,
  slides,
  openId,
  onClose,
  onOpen,
}: {
  readonly postId: string;
  readonly slides: readonly PreviewSlide[];
  readonly openId: string;
  readonly onClose: () => void;
  readonly onOpen: (id: string) => void;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  const startX = useRef<number | null>(null);
  const index = slides.findIndex((slide) => slideId(slide) === openId);
  const slide = slides[index];
  useEffect(() => {
    dialog.current?.focus();
  }, []);
  if (!slide) return null;
  const go = (step: number) => {
    const next = slides[index + step];
    if (next) onOpen(slideId(next));
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      go(1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      go(-1);
    } else if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    }
  };
  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    startX.current = (event.target as Element).closest("button") ? null : event.clientX;
  };
  const onPointerUp = (event: PointerEvent<HTMLDivElement>) => {
    if (startX.current == null) return;
    const delta = event.clientX - startX.current;
    startX.current = null;
    if (delta <= -SWIPE_PX) go(1);
    else if (delta >= SWIPE_PX) go(-1);
  };
  return (
    <div
      ref={dialog}
      className="linkedin-preview-viewer"
      role="dialog"
      aria-label="Picture"
      tabIndex={-1}
      onKeyDown={onKeyDown}
      onPointerDown={onPointerDown}
      onPointerUp={onPointerUp}
    >
      <p className="linkedin-preview-count">{index + 1}/{slides.length}</p>
      <button type="button" className="linkedin-preview-close" aria-label="Close picture" onClick={onClose}>
        <i className="bi bi-x-lg" aria-hidden="true" />
      </button>
      <button type="button" className="linkedin-preview-step linkedin-preview-step-prev" aria-label="Previous picture" disabled={index === 0} onClick={() => go(-1)}>
        <i className="bi bi-chevron-left" aria-hidden="true" />
      </button>
      <LinkedInPostPicture postId={postId} mediaId={slide.mediaId} alt={slide.alt} version={slide.version} />
      <button type="button" className="linkedin-preview-step linkedin-preview-step-next" aria-label="Next picture" disabled={index === slides.length - 1} onClick={() => go(1)}>
        <i className="bi bi-chevron-right" aria-hidden="true" />
      </button>
    </div>
  );
}
