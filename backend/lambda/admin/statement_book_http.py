"""HTTP handlers for a named statement book."""

from __future__ import annotations

import board_store
import evolvesprouts_finance as evolvesprouts_finance_mod
from contract_constants import (
    FINANCE_STATEMENT_BOOK_KEYS,
    MIRRORED_STATEMENT_BOOK_KEYS,
    STATEMENT_BOOK_LABELS,
)
from ddb_convert import _from_ddb_nested, _to_ddb_nested
from finance_store import (
    MirroredBookError,
    _finance_owner_ddb_key,
    _load_finance_owner,
    _normalize_finance_payload,
)
from http_common import (
    _audit,
    _json_response,
    _log_event,
    _parse_json_body,
    _request_id,
    not_found,
)
from parse_jobs import (
    _finalize_stuck_processing_job,
    _parse_job_key,
    _parse_job_public_doc,
    _path_statement_book_parse_job,
    enqueue_parse_statement_async_job,
)

# One module per mirrored book. Each exposes load_summary(table) and sync(table).
_STATEMENT_BOOK_MIRRORS = {
    evolvesprouts_finance_mod.BOOK: evolvesprouts_finance_mod,
}


def _statement_book_slug(book_key: str) -> str:
    if book_key in ("siuTinDei", "evolveSprouts", "findingAlpha"):
        return book_key.lower()
    out: list[str] = []
    for ch in book_key:
        if ch.isupper():
            out.append("-")
            out.append(ch.lower())
        else:
            out.append(ch)
    return "".join(out)


def _match_statement_book_path(path: str) -> tuple[str, str] | None:
    parts = [p for p in path.split("/") if p]
    if not parts:
        return None
    slug = parts[0]
    for key in FINANCE_STATEMENT_BOOK_KEYS:
        if _statement_book_slug(key) == slug:
            return key, slug
    return None


def handle_statement_book(event, method, path, user_sub, admin_claims):
    del admin_claims
    book_match = _match_statement_book_path(path)
    if book_match:
        book_key, slug = book_match
        book_label = STATEMENT_BOOK_LABELS.get(book_key, book_key)
        mirrored = book_key in MIRRORED_STATEMENT_BOOK_KEYS

        mirror = _STATEMENT_BOOK_MIRRORS.get(book_key) if mirrored else None
        if mirrored and mirror is None and path in (f"/{slug}/summary", f"/{slug}/sync"):
            return not_found()

        if mirror is not None and method == "GET" and path == f"/{slug}/summary":
            table = board_store.records_table()
            return _json_response(200, mirror.load_summary(table))

        if mirror is not None and method == "POST" and path == f"/{slug}/sync":
            table = board_store.records_table()
            try:
                result = mirror.queue_sync(table)
            except MirroredBookError as exc:
                return _json_response(502, {"message": str(exc)})
            return _json_response(200, result)

        if mirrored and method == "PUT":
            return _json_response(
                403,
                {"message": f"{book_label} records come from the product database and cannot be edited here."},
            )

        if mirrored and method == "POST" and path == f"/{slug}/parse-statement":
            return _json_response(
                403,
                {"message": f"{book_label} records come from the product database and cannot be edited here."},
            )

        if method == "GET" and path == f"/{slug}":
            table = board_store.records_table()
            return _json_response(200, {"data": _load_finance_owner(table, book_key)})

        if method == "PUT" and path == f"/{slug}":
            body = _parse_json_body(event)
            if not isinstance(body, dict):
                body = {}
            body = {**body, "defaultCurrency": "HKD"}
            if not isinstance(body.get("float"), dict):
                body["float"] = {"amount": 0, "currency": "HKD"}
            try:
                normalized = _normalize_finance_payload(body)
            except ValueError as exc:
                return _json_response(400, {"message": str(exc)})
            for i, ln in enumerate(normalized.get("lines") or []):
                if ln.get("type") == "mortgage":
                    return _json_response(
                        400,
                        {"message": f"lines[{i}].type must be income or expenditure"},
                    )
            table = board_store.records_table()
            ddb_item = {
                **_finance_owner_ddb_key(book_key),
                **_to_ddb_nested(normalized),
            }
            table.put_item(Item=ddb_item)
            _audit(user_sub, "FINANCE_PUT", book_key, event)
            return _json_response(200, {"data": normalized})

        if method == "GET" and path.startswith(f"/{slug}/parse-statement/jobs/"):
            job_id = _path_statement_book_parse_job(event, path, slug)
            if not job_id:
                return not_found()
            if not user_sub:
                return _json_response(400, {"message": "Missing sub claim"})
            table = board_store.records_table()
            raw = table.get_item(Key=_parse_job_key(job_id))
            item = raw.get("Item")
            if not item:
                return _json_response(404, {"message": "Job not found"})
            doc = _from_ddb_nested(item)
            if doc.get("ownerSub") != user_sub:
                return _json_response(403, {"message": "Forbidden"})
            if doc.get("house") != book_key:
                return _json_response(400, {"message": "Book does not match job"})
            doc = _finalize_stuck_processing_job(table, _parse_job_key(job_id), doc)
            return _json_response(200, _parse_job_public_doc(doc))

        if method == "POST" and path == f"/{slug}/parse-statement":
            if not user_sub:
                return _json_response(400, {"message": "Missing sub claim"})
            body = _parse_json_body(event)
            key = body.get("key")
            if not isinstance(key, str) or not key.strip():
                return _json_response(400, {"message": "key is required"})
            prefix = f"uploads/{user_sub}/"
            if not key.startswith(prefix):
                return _json_response(400, {"message": "Invalid key for this user"})
            line_type_only = body.get("lineTypeOnly")
            if line_type_only not in ("income", "expenditure"):
                return _json_response(
                    400,
                    {"message": "lineTypeOnly must be income or expenditure"},
                )
            try:
                job_id = enqueue_parse_statement_async_job(
                    house=book_key,
                    s3_keys=[key],
                    owner_sub=user_sub,
                    api_request_id=_request_id(event),
                    source="api",
                    line_type_only=line_type_only,
                )
            except Exception as exc:
                _log_event(
                    "error",
                    tag="parse_job_enqueue_failed",
                    err=str(exc)[:400],
                    request_id=_request_id(event),
                )
                return _json_response(
                    502,
                    {"message": "Could not start statement parse job"},
                )
            _log_event(
                "info",
                tag="parse_job_enqueued",
                sub=user_sub,
                house=book_key,
                job_id=job_id,
                request_id=_request_id(event),
            )
            return _json_response(202, {"jobId": job_id, "status": "pending"})
    return None
