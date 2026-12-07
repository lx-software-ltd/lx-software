"""Choose the OpenRouter reasoning knob for a LinkedIn draft.

A draft is a short JSON post. Thinking does not improve it, and a hybrid
model that spends the token budget on a trace returns a cut-off answer.
Models that allow it get reasoning disabled. Models that require it, and
any model that rejects the disabled request with OpenRouter's 400, get the
lowest effort they support and a larger token allowance. The trace stays
out of the reply so the parser sees the JSON.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest

import openrouter_client
from http_common import _log_event
from openrouter_message import OpenRouterError

# A post is a few hundred tokens. The first call leaves room for a verbose
# model; the retry after a cut-off answer doubles it.
DRAFT_MAX_TOKENS = 2000
DRAFT_RETRY_MAX_TOKENS = 4000
# A mandatory-reasoning model spends part of that budget thinking. The first
# call leaves room for a short trace plus the JSON; the cut-off retry is larger.
MANDATORY_MAX_TOKENS = 6000
MANDATORY_RETRY_MAX_TOKENS = 8000
MODELS_URL = "https://openrouter.ai/api/v1/models"
_CATALOGUE_TIMEOUT_SECONDS = 8
# Smallest first. ``none`` is omitted: sending it is the same as disabling
# reasoning, which is the request OpenRouter rejects.
_EFFORTS_SMALLEST_FIRST = ("minimal", "low", "medium", "high", "xhigh", "max")
REASONING_OFF = {"enabled": False, "exclude": True}

_LOCK = threading.Lock()
_records: dict[str, dict[str, Any]] | None = None
_learned: dict[str, DraftPolicy] = {}


@dataclass(frozen=True)
class DraftPolicy:
    """The reasoning payload and token ceiling for one draft call."""

    reasoning: dict[str, Any]
    max_tokens: int
    retry_max_tokens: int
    mandatory: bool


def off_policy() -> DraftPolicy:
    """Reasoning disabled. The ordinary draft budget."""
    return DraftPolicy(
        reasoning=dict(REASONING_OFF),
        max_tokens=DRAFT_MAX_TOKENS,
        retry_max_tokens=DRAFT_RETRY_MAX_TOKENS,
        mandatory=False,
    )


def mandatory_policy(reasoning: dict[str, Any] | None = None) -> DraftPolicy:
    """Lowest effort the model lists, with room for a short trace."""
    return DraftPolicy(
        reasoning={"effort": smallest_effort(reasoning or {}), "exclude": True},
        max_tokens=MANDATORY_MAX_TOKENS,
        retry_max_tokens=MANDATORY_RETRY_MAX_TOKENS,
        mandatory=True,
    )


def policy_from_reasoning(reasoning: Any) -> DraftPolicy:
    """Map one catalogue ``reasoning`` object onto a draft call."""
    if not isinstance(reasoning, dict) or not reasoning.get("mandatory"):
        return off_policy()
    return mandatory_policy(reasoning)


def smallest_effort(reasoning: dict[str, Any]) -> str:
    """The cheapest effort that still counts as reasoning. ``none`` is not one."""
    supported = reasoning.get("supported_efforts")
    if not isinstance(supported, list):
        return "low"
    names = {str(item) for item in supported}
    for effort in _EFFORTS_SMALLEST_FIRST:
        if effort in names:
            return effort
    rest = [str(item) for item in supported if str(item) and str(item) != "none"]
    return rest[-1] if rest else "low"


def disabled_was_rejected(exc: OpenRouterError) -> bool:
    """True when OpenRouter refused because reasoning cannot be turned off."""
    if exc.status != 400:
        return False
    text = f"{exc} {exc.body}".lower()
    return "reasoning is mandatory" in text or "cannot be disabled" in text


def clear_cache() -> None:
    """Drop the catalogue and any model this process learned requires reasoning."""
    global _records
    with _LOCK:
        _records = None
        _learned.clear()


def policy_for(model: str) -> DraftPolicy:
    """Catalogue policy for this slug. A learned rejection wins over the catalogue."""
    slug = (model or "").strip()
    with _LOCK:
        learned = _learned.get(slug)
    if learned is not None:
        return learned
    return policy_from_reasoning(_records_for().get(slug))


def chat(
    *,
    messages: list[dict[str, Any]],
    model: str,
    secrets_client: Any,
    timeout: int,
    max_tokens: int,
    reasoning: dict[str, Any],
    temperature: float,
    service: str,
    owner: str,
) -> openrouter_client.ChatCompletion:
    """One draft completion. A mandatory-reasoning 400 is retried once at low effort."""
    try:
        return _post(
            messages=messages,
            model=model,
            secrets_client=secrets_client,
            timeout=timeout,
            max_tokens=max_tokens,
            reasoning=reasoning,
            temperature=temperature,
            service=service,
            owner=owner,
        )
    except OpenRouterError as exc:
        if reasoning.get("enabled") is not False or not disabled_was_rejected(exc):
            raise
        fallback = _fallback_policy(model)
        _remember(model, fallback)
        _log_event("warning", tag="linkedin_draft_reasoning_required", model=model)
        return _post(
            messages=messages,
            model=model,
            secrets_client=secrets_client,
            timeout=timeout,
            max_tokens=max(max_tokens, fallback.max_tokens),
            reasoning=fallback.reasoning,
            temperature=temperature,
            service=service,
            owner=owner,
        )


def _fallback_policy(model: str) -> DraftPolicy:
    """Lowest effort from the catalogue row when we have one, otherwise ``low``."""
    record = _records_for().get((model or "").strip())
    if isinstance(record, dict) and record.get("supported_efforts"):
        return mandatory_policy(record)
    return mandatory_policy()


def _remember(model: str, policy: DraftPolicy) -> None:
    slug = (model or "").strip()
    if not slug:
        return
    with _LOCK:
        _learned[slug] = policy


def _post(
    *,
    messages: list[dict[str, Any]],
    model: str,
    secrets_client: Any,
    timeout: int,
    max_tokens: int,
    reasoning: dict[str, Any],
    temperature: float,
    service: str,
    owner: str,
) -> openrouter_client.ChatCompletion:
    return openrouter_client.chat_completion(
        messages=messages,
        model=model,
        secrets_client=secrets_client,
        timeout=timeout,
        json_mode=True,
        max_tokens=max_tokens,
        temperature=temperature,
        service=service,
        owner=owner,
        reasoning=reasoning,
    )


def catalogue_records(payload: Any) -> dict[str, dict[str, Any]]:
    """Slug to its ``reasoning`` object. Rows without an id are dropped."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        slug = str(row.get("id") or "").strip()
        if not slug:
            continue
        reasoning = row.get("reasoning")
        out[slug] = reasoning if isinstance(reasoning, dict) else {}
    return out


def _records_for() -> dict[str, dict[str, Any]]:
    """The catalogue, fetched once per process. A failure is cached as empty."""
    global _records
    with _LOCK:
        if _records is not None:
            return _records
    try:
        parsed = catalogue_records(_fetch_models())
    except (OSError, TimeoutError, json.JSONDecodeError, OpenRouterError, ValueError, urlerror.URLError) as exc:
        _log_event("warning", tag="linkedin_reasoning_catalogue_failed", error=str(exc)[:200])
        parsed = {}
    with _LOCK:
        if _records is None or (not _records and parsed):
            _records = parsed
        return _records


def _fetch_models() -> dict[str, Any]:
    req = urlrequest.Request(  # noqa: S310
        MODELS_URL,
        method="GET",
        headers={"Accept": "application/json"},
    )
    with urlrequest.urlopen(req, timeout=_CATALOGUE_TIMEOUT_SECONDS) as resp:  # noqa: S310 # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected # nosec B310
        raw = resp.read().decode("utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise OpenRouterError("OpenRouter models catalogue is not an object")
    return parsed
