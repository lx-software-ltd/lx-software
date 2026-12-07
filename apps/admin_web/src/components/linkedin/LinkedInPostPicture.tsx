import { useEffect, useRef, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { LINKEDIN_BYTES_KEY } from "../../hooks/useLinkedIn";
import { adminFetchJson } from "../../lib/apiAdminClient";

const MEDIA_CLASS = "d-block img-fluid border mb-2";

/**
 * A stored draft attachment. Safari on iPad will not play a video from a
 * `data:` address, so the bytes become a blob address. `d-block` puts the
 * media under the field label. An inline video sits beside that label.
 */
export function LinkedInPostPicture({
  postId,
  mediaId = "",
  alt,
  version,
}: {
  readonly postId: string;
  readonly mediaId?: string;
  readonly alt: string;
  readonly version: string;
}) {
  const query = useQuery({
    queryKey: [...LINKEDIN_BYTES_KEY, "post", postId, mediaId, version] as const,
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
  return <PictureBytes alt={alt} contentType={query.data.contentType} dataBase64={query.data.dataBase64} />;
}

function PictureBytes({
  alt,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  if (contentType.startsWith("video/")) {
    return <DraftVideo alt={alt} contentType={contentType} dataBase64={dataBase64} />;
  }
  return <DraftImage alt={alt} contentType={contentType} dataBase64={dataBase64} />;
}

function DraftVideo({
  alt,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  const ref = useBlobSrc<HTMLVideoElement>(contentType, dataBase64);
  return <video ref={ref} controls playsInline aria-label={alt} className={MEDIA_CLASS} />;
}

function DraftImage({
  alt,
  contentType,
  dataBase64,
}: {
  readonly alt: string;
  readonly contentType: string;
  readonly dataBase64: string;
}) {
  const ref = useBlobSrc<HTMLImageElement>(contentType, dataBase64);
  return <img ref={ref} alt={alt} className={MEDIA_CLASS} />;
}

function useBlobSrc<T extends HTMLImageElement | HTMLVideoElement>(
  contentType: string,
  dataBase64: string,
): RefObject<T | null> {
  const ref = useRef<T>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const url = URL.createObjectURL(base64ToBlob(dataBase64, contentType));
    el.src = url;
    return () => {
      URL.revokeObjectURL(url);
      el.removeAttribute("src");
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
