import { useState } from "react";
import { LinkedInPostPicture } from "./LinkedInPostPicture";

export type PreviewSlide = {
  readonly key: string;
  readonly mediaId: string;
  readonly alt: string;
  readonly version: string;
};

/** One frame at a time, with previous and next, as on LinkedIn. */
export function LinkedInPreviewCarousel({
  postId,
  slides,
}: {
  readonly postId: string;
  readonly slides: readonly PreviewSlide[];
}) {
  const [index, setIndex] = useState(0);
  const safe = Math.min(index, Math.max(0, slides.length - 1));
  if (safe !== index) setIndex(safe);
  const slide = slides[safe];
  if (!slide) return null;
  return (
    <div className="linkedin-preview-carousel" role="region" aria-roledescription="carousel" aria-label="Post pictures">
      <p className="linkedin-carousel-count" aria-live="polite">
        {safe + 1}/{slides.length}
      </p>
      {safe > 0 ? (
        <button type="button" className="linkedin-carousel-prev" aria-label="Previous picture" onClick={() => setIndex(safe - 1)}>
          <i className="bi bi-chevron-left" aria-hidden="true" />
        </button>
      ) : null}
      <LinkedInPostPicture postId={postId} mediaId={slide.mediaId} alt={slide.alt} version={slide.version} />
      {safe < slides.length - 1 ? (
        <button type="button" className="linkedin-carousel-next" aria-label="Next picture" onClick={() => setIndex(safe + 1)}>
          <i className="bi bi-chevron-right" aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}
