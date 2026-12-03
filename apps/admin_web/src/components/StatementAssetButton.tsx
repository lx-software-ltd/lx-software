function basenameFromAssetKey(key: string): string {
  const parts = key.trim().split("/");
  return parts[parts.length - 1] || key.trim();
}

/** Opens stored statement files in a new tab via a presigned URL (same pattern as Assets). */

export function StatementAssetLaunchButton({
  assetKey,
  openingPdfKey,
  onOpen,
}: {
  readonly assetKey: string;
  readonly openingPdfKey: string | null;
  readonly onOpen: (key: string) => void;
}) {
  const busy = openingPdfKey === assetKey;
  const base = basenameFromAssetKey(assetKey);
  const isPdf = base.toLowerCase().endsWith(".pdf");
  return (
    <button
      type="button"
      className="badge text-bg-light border align-middle btn btn-sm lh-base"
      title={`Open attachment (${base})`}
      aria-label={`Open attachment ${base}`}
      disabled={busy}
      onClick={(event) => {
        event.stopPropagation();
        onOpen(assetKey);
      }}
    >
      {busy ? (
        <span className="spinner-border spinner-border-sm" role="status" aria-hidden="true" />
      ) : (
        <>
          <i className={`bi me-1 ${isPdf ? "bi-file-earmark-pdf" : "bi-file-earmark"}`} aria-hidden="true" />
          {isPdf ? "PDF" : "File"}
        </>
      )}
    </button>
  );
}
