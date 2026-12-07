import { useQuery } from "@tanstack/react-query";
import { adminFetchJson } from "../../lib/apiAdminClient";
import { postPictureQueryKey } from "../../lib/linkedinAttachments";
import { LINKEDIN_POST_MEDIA_ACCEPT, type LinkedInPost } from "../../lib/linkedinModel";

function pictureNumberOffset(post: LinkedInPost): number {
  const image = post.image;
  if (!image || image.contentType?.startsWith("video/")) return 0;
  if (image.contentType || image.status === "pending" || image.status === "failed") return 1;
  return 0;
}

function PostPicture({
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
  const src = `data:${query.data.contentType};base64,${query.data.dataBase64}`;
  if (query.data.contentType.startsWith("video/")) {
    return <video src={src} controls playsInline aria-label={alt} className="img-fluid border mb-2" />;
  }
  return <img src={src} alt={alt} className="img-fluid border mb-2" />;
}

export function LinkedInAttachmentGallery({
  post,
  onRemove,
}: {
  readonly post: LinkedInPost;
  readonly onRemove?: (mediaId?: string) => void;
}) {
  const primary = post.image?.contentType ? post.image : null;
  const extras = post.media ?? [];
  if (!primary && extras.length === 0) return null;
  const primaryVideo = Boolean(primary?.contentType?.startsWith("video/"));
  const pictureOffset = pictureNumberOffset(post);
  return (
    <div className="d-flex flex-column gap-2 mb-2">
      {primary ? (
        <div>
          <PostPicture
            postId={post.postId}
            alt={primary.caption || (primaryVideo ? "Draft video" : "Draft picture")}
            version={`${post.updatedAt ?? ""}:${primary.status ?? ""}:${primary.contentType ?? ""}`}
          />
          {onRemove ? (
            <button
              type="button"
              className="btn btn-link btn-sm px-0"
              aria-label={primaryVideo ? "Remove video" : "Remove picture 1"}
              onClick={() => onRemove()}
            >
              {primaryVideo ? "Remove video" : "Remove picture"}
            </button>
          ) : null}
        </div>
      ) : null}
      {extras.map((item, index) => {
        const label = `Remove picture ${pictureOffset + index + 1}`;
        return (
          <div key={item.mediaId}>
            <PostPicture
              postId={post.postId}
              mediaId={item.mediaId}
              alt={item.caption || "Draft picture"}
              version={item.mediaId}
            />
            {onRemove ? (
              <button
                type="button"
                className="btn btn-link btn-sm px-0"
                aria-label={label}
                onClick={() => onRemove(item.mediaId)}
              >
                Remove picture
              </button>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export function LinkedInAttachmentPicker({
  formId,
  disabled,
  busyLabel,
  showCancel,
  onFiles,
  onCancel,
}: {
  readonly formId: string;
  readonly disabled: boolean;
  readonly busyLabel: string;
  readonly showCancel: boolean;
  readonly onFiles: (files: File[]) => void;
  readonly onCancel: () => void;
}) {
  return (
    <>
      <input
        id={`${formId}-image`}
        className="form-control"
        type="file"
        multiple
        accept={LINKEDIN_POST_MEDIA_ACCEPT}
        disabled={disabled}
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = "";
          if (files.length > 0) onFiles(files);
        }}
      />
      {busyLabel ? (
        <p className="small mb-1">
          {busyLabel}
          {showCancel ? (
            <button type="button" className="btn btn-link btn-sm px-2 py-0" onClick={onCancel}>
              Cancel
            </button>
          ) : null}
        </p>
      ) : null}
      <p className="form-text mb-0">
        Add more than one. LinkedIn takes up to 20 pictures, or one video on its own. PNG or JPEG, resized to stay
        under 1.5 MB. A GIF stays a GIF, up to 3 MB. An H.264 MP4 under 3 MB is stored as itself when its length is
        known. A video from the iPad is prepared as an MP4 under 3 MB, from 3 to 90 seconds.
      </p>
    </>
  );
}
