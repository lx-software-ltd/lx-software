"""Admin API: parse statement."""

from __future__ import annotations

import os
import uuid
from typing import Any

import board_store
import openrouter_usage
import runtime
from admin_runtime import _get_secretsmanager_client
from botocore.exceptions import ClientError
from contract_constants import (
    DEFAULT_FINANCE_CURRENCY,
    FINANCE_LINE_TYPES,
    MAX_SOURCE_ASSET_KEYS_PER_LINE,
)
from ddb_convert import _to_ddb_nested
from finance_store import (
    _finance_owner_ddb_key,
    _line_source_asset_keys_raw,
    _load_finance_owner,
    _normalize_finance_payload,
    _persist_asset_meta_after_parse,
)
from http_common import _audit, _log_event
from openrouter_client import SERVICE_STATEMENT_PARSER, add_usage


class _ParseStatementError(Exception):
    """User-facing error for the /finance/{house}/parse-statement endpoint."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _added_line_summaries(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact fields for the parse-job success email.

    Callers pass the normalized rows that were saved. Every dict row is kept so
    the list length matches ``addedLines``; unknown amounts stay ``None`` and
    the mail formatter renders them as ``?``.
    """
    out: list[dict[str, Any]] = []
    for line in lines:
        if not isinstance(line, dict):
            continue
        gross = line.get("grossAmount")
        amount: float | None
        if isinstance(gross, bool) or gross is None:
            amount = None
        elif isinstance(gross, (int, float)):
            amount = float(gross)
        else:
            # Do not coerce strings; saved finance lines use numbers.
            amount = None
        description = str(line.get("description") or "").strip()
        out.append(
            {
                "dateUtc": str(line.get("dateUtc") or "").strip(),
                "type": str(line.get("type") or "").strip(),
                "description": description[:500],
                "grossAmount": amount,
                "currency": str(line.get("currency") or "").strip(),
            }
        )
    return out


def _path_finance_house_for_parse(event: dict[str, Any], path: str) -> str | None:
    """Pull the {house} segment out of /finance/{house}/parse-statement."""
    pp = (event.get("pathParameters") or {}).get("house")
    if isinstance(pp, str) and pp.strip():
        return pp.strip().lower()
    parts = [p for p in path.split("/") if p]
    if len(parts) == 3 and parts[0] == "finance" and parts[2] == "parse-statement":
        return parts[1].lower()
    return None


def _resolve_parse_line_type_filter(
    *,
    mortgage_only: bool,
    line_type_only: str | None,
) -> str | None:
    """Return the line type to keep, or None to keep every extracted row."""
    if mortgage_only:
        return "mortgage"
    if isinstance(line_type_only, str) and line_type_only.strip():
        t = line_type_only.strip().lower()
        if t in FINANCE_LINE_TYPES:
            return t
    return None


def _statement_basename_already_imported(house_data: dict[str, Any], basename: str) -> bool:
    """True if any finance line references an asset with this exact filename."""
    return bool(_prior_keys_with_basename(house_data, basename, exclude=set()))


def _imported_asset_keys(house_data: dict[str, Any]) -> set[str]:
    """S3 keys already stored on a finance line."""
    found: set[str] = set()
    for ln in house_data.get("lines") or []:
        if isinstance(ln, dict):
            found.update(_line_source_asset_keys_raw(ln))
    return found


def _prior_keys_with_basename(house_data: dict[str, Any], basename: str, *, exclude: set[str]) -> list[str]:
    """Imported asset keys whose filename matches, skipping ``exclude``."""
    found: list[str] = []
    seen: set[str] = set()
    for ln in house_data.get("lines") or []:
        if not isinstance(ln, dict):
            continue
        for key in _line_source_asset_keys_raw(ln):
            if key in exclude or key in seen or os.path.basename(key) != basename:
                continue
            seen.add(key)
            found.append(key)
    return found


def _object_fingerprint(head: dict[str, Any]) -> tuple[int, str] | None:
    """Size plus S3 etag, or None when the head response cannot be compared."""
    try:
        size = int(head.get("ContentLength") or 0)
    except (TypeError, ValueError):
        return None
    etag = str(head.get("ETag") or "").strip().strip('"')
    if size <= 0 or not etag:
        return None
    return size, etag


def _merge_duplicate_content(current: str | None, nxt: str) -> str:
    """Prefer ``same``, then ``different``, then ``unknown``."""
    if current == "same" or nxt == "same":
        return "same"
    if current == "different" or nxt == "different":
        return "different"
    return "unknown"


def _duplicate_basename_content(*, bucket: str, head: dict[str, Any], prior_keys: list[str]) -> str:
    """``same`` when size and etag match an earlier object, else ``different`` or ``unknown``."""
    current = _object_fingerprint(head)
    if current is None or not prior_keys:
        return "unknown"
    saw_different = False
    for key in prior_keys:
        try:
            prior_head = runtime._s3.head_object(Bucket=bucket, Key=key)
        except ClientError:
            continue
        prior = _object_fingerprint(_g if isinstance(_g := prior_head, dict) else {})
        if prior is None:
            continue
        if prior == current:
            return "same"
        saw_different = True
    return "different" if saw_different else "unknown"


def _repeat_import_fields(basenames: list[str], content: str | None, skipped_keys: list[str]) -> dict[str, Any]:
    """Notes for the job record and the operator mail. Empty when nothing repeated."""
    names: list[str] = []
    seen: set[str] = set()
    for name in basenames:
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    out: dict[str, Any] = {}
    if names:
        out["duplicateBasenames"] = names
        out["duplicateBasenameContent"] = content or "unknown"
    if skipped_keys:
        out["skippedExistingAssetKeys"] = list(skipped_keys)
    return out


def execute_parse_statement(
    *,
    house: str,
    s3_keys: list[str],
    user_sub: str | None,
    request_id: str,
    event: dict[str, Any],
    mortgage_only: bool = False,
    line_type_only: str | None = None,
) -> dict[str, Any]:
    """Run OpenRouter on one or more assets and append parsed lines.

    Each new line gets ``sourceAssetKeys`` set to the full ordered list of
    ``s3_keys`` (same idea as attaching every PDF from one import to every
    extracted line in the admin UI). Used by the HTTP API and inbound-email.

    When ``mortgage_only`` is true, only parsed lines with ``type`` ``mortgage``
    are appended; all other extracted rows are discarded. ``line_type_only``
    does the same for any finance line type (used by Siu Tin Dei tabs).

    A new S3 key whose basename is already on an imported line is still parsed.
    Extracted lines are appended. Inbound mail uses a fresh key per message,
    so a re-sent statement must not fail the job. A key that is already on a
    line is skipped: a retried job must not append those lines again.

    Raises ``_ParseStatementError`` on user-facing failures.

    Returns a dict with ``data``, ``addedLines``, ``addedLineSummaries``,
    ``sourceAssetKeys``, and legacy ``sourceAssetKey`` (first key).
    Summaries are compact enough for the operator notify email.
    """
    keys_ordered: list[str] = []
    seen: set[str] = set()
    for k in s3_keys:
        if not isinstance(k, str) or not k.strip():
            continue
        kk = k.strip()
        if kk not in seen:
            seen.add(kk)
            keys_ordered.append(kk)
    if not keys_ordered:
        raise _ParseStatementError(400, "At least one S3 key is required")
    if len(keys_ordered) > MAX_SOURCE_ASSET_KEYS_PER_LINE:
        raise _ParseStatementError(
            400,
            f"At most {MAX_SOURCE_ASSET_KEYS_PER_LINE} statement files per import",
        )

    bucket = os.environ["ASSETS_BUCKET_NAME"]
    _log_event(
        "info",
        tag="parse_statement_start",
        sub=user_sub,
        house=house,
        key=",".join(keys_ordered)[:512],
        request_id=request_id,
        mortgage_only=mortgage_only,
        line_type_only=line_type_only,
    )

    table = board_store.records_table()
    house_data = _load_finance_owner(table, house)

    imported_keys = _imported_asset_keys(house_data)
    file_meta: list[tuple[str, str, dict[str, Any]]] = []
    skipped_keys: list[str] = []
    duplicate_basenames: list[str] = []
    duplicate_content: str | None = None
    for s3_key in keys_ordered:
        file_name = os.path.basename(s3_key)
        if s3_key in imported_keys:
            skipped_keys.append(s3_key)
            duplicate_basenames.append(file_name)
            duplicate_content = _merge_duplicate_content(duplicate_content, "same")
            _log_event(
                "info",
                tag="parse_statement_skip_existing_asset_key",
                sub=user_sub,
                house=house,
                key=s3_key[:512],
                request_id=request_id,
            )
            continue
        try:
            head = runtime._s3.head_object(Bucket=bucket, Key=s3_key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                _log_event(
                    "warning",
                    tag="parse_statement_not_in_bucket",
                    sub=user_sub,
                    house=house,
                    key=s3_key[:512],
                    s3_error_code=code,
                    request_id=request_id,
                )
                raise _ParseStatementError(400, "Object not found in bucket") from exc
            raise
        if _statement_basename_already_imported(house_data, file_name):
            duplicate_basenames.append(file_name)
            duplicate_content = _merge_duplicate_content(
                duplicate_content,
                _duplicate_basename_content(
                    bucket=bucket,
                    head=head,
                    prior_keys=_prior_keys_with_basename(house_data, file_name, exclude={s3_key}),
                ),
            )
            _log_event(
                "info",
                tag="parse_statement_duplicate_basename",
                sub=user_sub,
                house=house,
                basename=file_name[:256],
                request_id=request_id,
            )
        file_meta.append((s3_key, file_name, head))

    repeat = _repeat_import_fields(duplicate_basenames, duplicate_content, skipped_keys)
    if not file_meta:
        _log_event(
            "info",
            tag="parse_statement_skipped_existing_assets",
            sub=user_sub,
            house=house,
            key=",".join(skipped_keys)[:512],
            request_id=request_id,
        )
        return {
            "data": house_data,
            "addedLines": 0,
            "addedLineSummaries": [],
            "sourceAssetKeys": list(keys_ordered),
            "sourceAssetKey": keys_ordered[0],
            "usage": {**add_usage(None, None), "calls": 0},
            **repeat,
        }

    default_currency = house_data.get("defaultCurrency", DEFAULT_FINANCE_CURRENCY)

    # Lazy-import the parser so unit tests can stub urllib without paying
    # the import cost on unrelated routes.
    from openrouter_statement_parser import parse_statement_from_asset

    all_parsed_raw_lines: list[dict[str, Any]] = []
    parse_usage = add_usage(None, None)
    parse_calls = 0
    for s3_key, file_name, head in file_meta:
        content_type = head.get("ContentType") or ""
        object_size = int(head.get("ContentLength") or 0)
        _log_event(
            "info",
            tag="parse_statement_object_loaded",
            sub=user_sub,
            house=house,
            key=s3_key[:512],
            object_content_type=content_type[:128],
            object_size_bytes=object_size,
            default_currency=default_currency,
            request_id=request_id,
        )
        try:
            parsed = parse_statement_from_asset(
                s3_client=runtime._s3,
                secrets_client=_get_secretsmanager_client(),
                bucket=bucket,
                s3_key=s3_key,
                file_name=file_name,
                content_type=content_type,
                default_currency=default_currency,
                owner=house,
            )
            parse_usage = add_usage(parse_usage, parsed.get("usage"))
            parse_calls += 1
        except RuntimeError as exc:
            _log_event(
                "warning",
                tag="parse_statement_failed",
                sub=user_sub,
                house=house,
                key=s3_key[:512],
                error=str(exc)[:500],
                request_id=request_id,
            )
            raise _ParseStatementError(502, f"Statement parser failed: {exc}") from exc
        for raw_line in parsed.get("lines") or []:
            if isinstance(raw_line, dict):
                all_parsed_raw_lines.append(raw_line)

    type_filter = _resolve_parse_line_type_filter(
        mortgage_only=mortgage_only,
        line_type_only=line_type_only,
    )
    if type_filter:
        all_parsed_raw_lines = [
            ln
            for ln in all_parsed_raw_lines
            if isinstance(ln, dict) and str(ln.get("type", "")).strip().lower() == type_filter
        ]

    fresh_keys = [s3_key for s3_key, _, _ in file_meta]
    new_lines: list[dict[str, Any]] = []
    for raw_line in all_parsed_raw_lines:
        nl = {
            **raw_line,
            "id": uuid.uuid4().hex,
            "sourceAssetKeys": list(fresh_keys),
        }
        nl.pop("sourceAssetKey", None)
        new_lines.append(nl)
    _log_event(
        "info",
        tag="parse_statement_extracted",
        sub=user_sub,
        house=house,
        key=",".join(keys_ordered)[:512],
        added_lines=len(new_lines),
        existing_lines=len(house_data.get("lines", []) or []),
        cost_usd=(parse_usage or {}).get("cost"),
        request_id=request_id,
    )
    try:
        if parse_calls:
            openrouter_usage.add_usage_day(
                table,
                service=SERVICE_STATEMENT_PARSER,
                owner=house,
                usage=parse_usage,
                calls=parse_calls,
            )
    except Exception as exc:  # pragma: no cover - accounting must not break import
        _log_event(
            "warning",
            tag="openrouter_usage_record_failed",
            house=house,
            error=str(exc)[:200],
            request_id=request_id,
        )

    merged_payload = {
        "defaultCurrency": house_data.get("defaultCurrency", DEFAULT_FINANCE_CURRENCY),
        "float": house_data.get(
            "float",
            {"amount": 0, "currency": DEFAULT_FINANCE_CURRENCY},
        ),
        "lines": list(house_data.get("lines", [])) + new_lines,
    }

    try:
        normalized = _normalize_finance_payload(merged_payload)
    except ValueError as exc:
        raise _ParseStatementError(500, f"Parsed lines failed validation: {exc}") from exc

    ddb_item = {**_finance_owner_ddb_key(house), **_to_ddb_nested(normalized)}
    table.put_item(Item=ddb_item)
    for s3_key, file_name, head in file_meta:
        _persist_asset_meta_after_parse(
            table=table,
            s3_key=s3_key,
            house=house,
            head=head,
            file_name=file_name,
            request_id=request_id,
            owner_sub=user_sub,
        )
    audit_event = {
        **event,
        "requestContext": {
            **event.get("requestContext", {}),
            "requestId": request_id,
            "http": {
                **(event.get("requestContext") or {}).get("http", {}),
                "requestId": request_id,
            },
        },
    }
    audit_target = f"{house}|{','.join(keys_ordered)}"[:1024]
    _audit(user_sub, "FINANCE_PARSE_STATEMENT", audit_target, audit_event)

    saved_new = list(normalized.get("lines") or [])[-len(new_lines) :] if new_lines else []
    return {
        "data": normalized,
        "addedLines": len(new_lines),
        "addedLineSummaries": _added_line_summaries(saved_new),
        "sourceAssetKeys": list(fresh_keys),
        "sourceAssetKey": fresh_keys[0],
        "usage": {**parse_usage, "calls": parse_calls},
        **repeat,
    }
