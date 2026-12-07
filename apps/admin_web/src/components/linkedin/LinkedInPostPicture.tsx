import { useEffect, useRef, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminFetchJson } from "../../lib/apiAdminClient";
import { postPictureQueryKey } from "../../lib/linkedinAttachments";

const MEDIA_CLASS = "d-block border mb-2 linkedin-draft-media";

/**
 * A stored draft attachment. The page policy allows pictures from a `data:`
 * address and video from a `blob:` address. `d-block` puts the media under
 * the field label. Its own shape comes from the stylesheet: the box is
 * capped by the column and the screen, and the picture is not restamped
 * after it loads.
 */
export function LinkedInPostPicture({
  postId,
  mediaId = "",
  alt,
  version,
  bare = false,
}: {
  readonly postId: string;
  readonly mediaId?: string;
  readonly alt: string;
  readonly version: string;
  /** Fill a collage tile. The editor and the opened picture keep the frame chrome. */
  readonly bare?: boolean;
}) {
  const query = useQuery({
    queryKey: postPictureQueryKey(postId, mediaId, version),
    queryFn: () => {
      const suffix = mediaId ? `?mediaId=${encodeURIComponent(mediaId)}` : "";
      return adminFetchJson<{ contentType: string; dataBase64: string }>(
        `/v1/admin/lx-software/linkedin/posts/${postId}/image${suffix}`,
      );
    },
    retry: false,
    staleTime: Infinity,
  });
  if (!query.data) return null;
  return (
    <PictureBytes
      alt={alt}
      bare={bare}
      contentType={query.data.contentType}
      dataBase64={query.data.dataBase64}
    />
  );
}

function mediaClass(bare: boolean): string {
  return bare ? "linkedin-draft-media linkedin-draft-media-fill" : MEDIA_CLASS;
}

function PictureBytes({
  alt,
  bare,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly bare: boolean;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  if (contentType.startsWith("video/")) {
    return <DraftVideo alt={alt} bare={bare} contentType={contentType} dataBase64={dataBase64} />;
  }
  return <DraftImage alt={alt} bare={bare} contentType={contentType} dataBase64={dataBase64} />;
}

function DraftVideo({
  alt,
  bare,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly bare: boolean;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  const ref = useBlobSrc(contentType, dataBase64);
  return <video ref={ref} controls playsInline aria-label={alt} className={mediaClass(bare)} />;
}

function DraftImage({
  alt,
  bare,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly bare: boolean;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  return <img src={`data:${contentType};base64,${dataBase64}`} alt={alt} className={mediaClass(bare)} />;
}

const blobUrls = new Map<string, { url: string; users: number }>();

function retainBlob(contentType: string, dataBase64: string): string {
  const key = `${contentType}\0${dataBase64}`;
  const existing = blobUrls.get(key);
  if (existing) {
    existing.users += 1;
    return existing.url;
  }
  const url = URL.createObjectURL(base64ToBlob(dataBase64, contentType));
  blobUrls.set(key, { url, users: 1 });
  return url;
}

function releaseBlob(contentType: string, dataBase64: string): void {
  const key = `${contentType}\0${dataBase64}`;
  const existing = blobUrls.get(key);
  if (!existing) return;
  existing.users -= 1;
  if (existing.users > 0) return;
  URL.revokeObjectURL(existing.url);
  blobUrls.delete(key);
}

function useBlobSrc(
  contentType: string,
  dataBase64: string,
): RefObject<HTMLVideoElement | null> {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.src = retainBlob(contentType, dataBase64);
    return () => {
      el.removeAttribute("src");
      releaseBlob(contentType, dataBase64);
    };
  }, [contentType, dataBase64]);
  return ref;
}

function base64ToBlob(data: string, contentType: string): Blob {
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return new Blob([bytes.buffer], { type: contentType });
}
