import { LINKEDIN_BYTES_KEY } from "../hooks/useLinkedIn";
import { linkedInUploadType } from "./fitLinkedInImage";
import {
  LINKEDIN_MIXED_MEDIA_ERROR,
  LINKEDIN_POST_MEDIA_MAX,
  LINKEDIN_TOO_MANY_PICTURES_ERROR,
  type LinkedInPost,
} from "./linkedinModel";

export function postPictureQueryKey(postId: string, mediaId: string, version: string) {
  // Extra bytes never change, so a caption edit must not download them again.
  if (mediaId) return [...LINKEDIN_BYTES_KEY, "post", postId, mediaId] as const;
  return [...LINKEDIN_BYTES_KEY, "post", postId, "", version] as const;
}

export function linkedInBatchRefusal(post: LinkedInPost, files: readonly File[]): string | null {
  let videos = 0;
  let pictures = 0;
  for (const file of files) {
    const kind = linkedInUploadType(file);
    if (kind === "video") videos += 1;
    else if (kind) pictures += 1;
  }
  const image = post.image;
  const primaryVideo = image?.contentType === "video/mp4";
  const primaryPicture = Boolean(image?.contentType && !primaryVideo) || image?.status === "pending";
  const extras = post.media ?? [];
  const storedPictures =
    (primaryPicture ? 1 : 0) + extras.filter((row) => row.contentType && row.contentType !== "video/mp4").length;
  const storedVideos = (primaryVideo ? 1 : 0) + extras.filter((row) => row.contentType === "video/mp4").length;
  const mixed =
    (videos > 0 && (pictures > 0 || storedPictures > 0 || storedVideos > 0 || videos > 1)) ||
    (pictures > 0 && storedVideos > 0);
  if (mixed) return LINKEDIN_MIXED_MEDIA_ERROR;
  if (pictures > 0 && storedPictures + pictures > LINKEDIN_POST_MEDIA_MAX) return LINKEDIN_TOO_MANY_PICTURES_ERROR;
  return null;
}
