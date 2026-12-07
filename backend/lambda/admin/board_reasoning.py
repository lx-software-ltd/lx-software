"""Choose the OpenRouter reasoning knob for one Siutindei board call.

Meetings and reviews have a small token allowance. A model that thinks by
default can spend that allowance on a trace and return no JSON. Models that
allow it get reasoning disabled. Models that require it, and any model that
rejects the disabled request, get the lowest effort they support plus a
short token headroom. The trace stays out of the reply. One model row is
read, kept for ten minutes, and a failed read is tried again after a minute.
This cache belongs to the board. Another product learning that a model must
think does not change the next board call.
"""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, replace
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import quote

from http_common import _log_event
from openrouter_message import OpenRouterError

# Low effort still spends some of the completion budget on the trace.
REASONING_HEADROOM = 1000
# One model row. A success is reused for ten minutes. A failed read is
# tried again after a minute so a warm Lambda does not keep the outage.
CATALOGUE_TTL_SECONDS = 600
CATALOGUE_FAILURE_TTL_SECONDS = 60
_CATALOGUE_TIMEOUT_SECONDS = 3
_MODEL_URL_PREFIX = "https://openrouter.ai/api/v1/model/"
# author/name, including a variant suffix such as ``name:free``. Anything
# else is not fetched, so a slug cannot change the host or the path.
_SLUG_RE = re.compile(r"^([A-Za-z0-9._~-]+)/([A-Za-z0-9._~:+-]+)$")
# Smallest first. ``none`` is omitted: sending it is the same as disabling
# reasoning, which is the request OpenRouter rejects. A row with no effort
# list accepts every effort, so ``low`` is the one we send.
_EFFORTS_SMALLEST_FIRST = ("minimal", "low", "medium", "high", "xhigh", "max")
REASONING_OFF = {"enabled": False, "exclude": True}
_MISS = object()

_LOCK = threading.Lock()
_now = time.monotonic


@dataclass
class _CacheEntry:
    reasoning: dict[str, Any] | None
    expires_at: float


_cache: dict[str, _CacheEntry] = {}
_waiters: dict[str, threading.Event] = {}
_learned: dict[str, tuple[BoardPolicy, float]] = {}


@dataclass(frozen=True)
class BoardPolicy:
    """The reasoning payload for one board call. The caller keeps its own token ceiling."""

    reasoning: dict[str, Any]
    mandatory: bool


def off_policy() -> BoardPolicy:
    """Reasoning disabled. The caller's token allowance is unchanged."""
    return BoardPolicy(reasoning=dict(REASONING_OFF), mandatory=False)


def mandatory_policy(reasoning: dict[str, Any] | None = None) -> BoardPolicy:
    """Lowest effort the model lists. The caller adds the headroom."""
    return BoardPolicy(
        reasoning={"effort": smallest_effort(reasoning or {}), "exclude": True},
        mandatory=True,
    )


def policy_from_reasoning(reasoning: Any) -> BoardPolicy:
    """Map one catalogue ``reasoning`` object onto a board call."""
    if not isinstance(reasoning, dict) or not reasoning.get("mandatory"):
        return off_policy()
    return mandatory_policy(reasoning)


def smallest_effort(reasoning: dict[str, Any]) -> str:
    """The cheapest effort that still counts as reasoning. ``none`` is not one.

    A missing effort list means the catalogue accepts every effort, so ``low``
    is allowed. It is not a guess reserved for an unknown model.
    """
    supported = reasoning.get("supported_efforts")
    if not isinstance(supported, list) or not supported:
        return "low"
    names = {str(item) for item in supported}
    for effort in _EFFORTS_SMALLEST_FIRST:
        if effort in names:
            return effort
    rest = [str(item) for item in supported if str(item) and str(item) != "none"]
    return rest[-1] if rest else "low"


def larger_effort(effort: str) -> str | None:
    """The next effort up, or None at the top of the ladder."""
    try:
        index = _EFFORTS_SMALLEST_FIRST.index(effort)
    except ValueError:
        return None
    if index + 1 >= len(_EFFORTS_SMALLEST_FIRST):
        return None
    return _EFFORTS_SMALLEST_FIRST[index + 1]


def disabled_was_rejected(exc: OpenRouterError) -> bool:
    """True when OpenRouter refused because reasoning cannot be turned off."""
    if exc.status != 400:
        return False
    text = f"{exc} {exc.body}".lower()
    return "reasoning is mandatory" in text or "cannot be disabled" in text


def adjust_policy(policy: BoardPolicy, exc: OpenRouterError) -> BoardPolicy | None:
    """One more payload when the provider rejects ``exclude`` or the effort.

    ``exclude: true`` means the model still reasons and the trace is left out
    of the reply. A provider that treats it as disabling reasoning gets the
    same effort without that field. A provider that rejects the effort gets
    the next larger one. Anything else is returned to the caller.
    """
    if exc.status != 400:
        return None
    text = f"{exc} {exc.body}".lower()
    reasoning = dict(policy.reasoning)
    if reasoning.get("exclude") and ("exclude" in text or disabled_was_rejected(exc)):
        reasoning.pop("exclude", None)
        return replace(policy, reasoning=reasoning)
    effort = reasoning.get("effort")
    if isinstance(effort, str) and "effort" in text:
        nxt = larger_effort(effort)
        if nxt is None:
            return None
        reasoning["effort"] = nxt
        return replace(policy, reasoning=reasoning)
    return None


def model_url(slug: str) -> str | None:
    """The single-model catalogue URL, or None when the slug is not author/name."""
    match = _SLUG_RE.fullmatch((slug or "").strip())
    if match is None:
        return None
    author = quote(match.group(1), safe="")
    name = quote(match.group(2), safe="")
    return f"{_MODEL_URL_PREFIX}{author}/{name}"


def clear_cache() -> None:
    """Drop cached rows and any model this process learned requires reasoning."""
    with _LOCK:
        _cache.clear()
        _learned.clear()
        for event in _waiters.values():
            event.set()
        _waiters.clear()


def policy_for(model: str) -> BoardPolicy:
    """Catalogue policy for this slug. A fresh learned rejection wins."""
    slug = (model or "").strip()
    learned = _learned_fresh(slug)
    if learned is not None:
        return learned
    return policy_from_reasoning(_reasoning_for(slug))


def policy_after_rejection(model: str, reasoning: dict[str, Any], exc: OpenRouterError) -> BoardPolicy | None:
    """The next payload after a reasoning 400, remembered for the catalogue TTL.

    A disabled call that the provider refuses becomes the lowest effort. A
    later 400 that names ``exclude`` or the effort is adjusted once. Any
    other error is left for the caller to raise.
    """
    if reasoning.get("enabled") is False and disabled_was_rejected(exc):
        fallback = _fallback_policy(model)
        _remember(model, fallback)
        return fallback
    current = BoardPolicy(
        reasoning=dict(reasoning),
        mandatory=reasoning.get("enabled") is not False,
    )
    adjusted = adjust_policy(current, exc)
    if adjusted is None:
        return None
    _remember(model, adjusted)
    return adjusted


def reasoning_from_model(payload: Any) -> dict[str, Any]:
    """The ``reasoning`` object on one model row. A missing object is empty."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise OpenRouterError("OpenRouter model catalogue is not an object")
    reasoning = data.get("reasoning")
    return dict(reasoning) if isinstance(reasoning, dict) else {}


def _fallback_policy(model: str) -> BoardPolicy:
    """Lowest listed effort, or ``low`` when the row has no effort list."""
    record = _reasoning_for((model or "").strip())
    return mandatory_policy(record if isinstance(record, dict) else None)


def _remember(model: str, policy: BoardPolicy) -> None:
    slug = (model or "").strip()
    if not slug:
        return
    with _LOCK:
        _learned[slug] = (policy, _now() + CATALOGUE_TTL_SECONDS)


def _learned_fresh(slug: str) -> BoardPolicy | None:
    with _LOCK:
        row = _learned.get(slug)
        if row is None or row[1] <= _now():
            if row is not None:
                _learned.pop(slug, None)
            return None
        return row[0]


def _unexpired(entry: _CacheEntry | None) -> Any:
    if entry is None or entry.expires_at <= _now():
        return _MISS
    return entry.reasoning


def _reasoning_for(slug: str) -> dict[str, Any] | None:
    """One model's reasoning row. Concurrent callers share the read."""
    if model_url(slug) is None:
        return None
    with _LOCK:
        cached = _unexpired(_cache.get(slug))
        if cached is not _MISS:
            return cached
        waiting = _waiters.get(slug)
        if waiting is None:
            waiting = threading.Event()
            _waiters[slug] = waiting
            leader = True
        else:
            leader = False
    if not leader:
        waiting.wait(_CATALOGUE_TIMEOUT_SECONDS + 1)
        with _LOCK:
            cached = _unexpired(_cache.get(slug))
            return None if cached is _MISS else cached
    reasoning: dict[str, Any] | None = None
    ttl = CATALOGUE_FAILURE_TTL_SECONDS
    try:
        reasoning, ttl = _read_row(slug)
    finally:
        with _LOCK:
            _cache[slug] = _CacheEntry(reasoning, _now() + ttl)
            waiter = _waiters.pop(slug, None)
        if waiter is not None:
            waiter.set()
    return reasoning


def _read_row(slug: str) -> tuple[dict[str, Any] | None, int]:
    try:
        return reasoning_from_model(_fetch_model(slug)), CATALOGUE_TTL_SECONDS
    except urlerror.HTTPError as exc:
        if exc.code == 404:
            return {}, CATALOGUE_TTL_SECONDS
        _log_event("warning", tag="board_reasoning_catalogue_failed", model=slug, error=str(exc)[:200])
    except (OSError, TimeoutError, json.JSONDecodeError, OpenRouterError, ValueError, urlerror.URLError) as exc:
        _log_event("warning", tag="board_reasoning_catalogue_failed", model=slug, error=str(exc)[:200])
    return None, CATALOGUE_FAILURE_TTL_SECONDS


def _fetch_model(slug: str) -> dict[str, Any]:
    url = model_url(slug)
    if url is None:
        raise OpenRouterError("OpenRouter model slug is not author/name")
    req = urlrequest.Request(  # noqa: S310
        url,
        method="GET",
        headers={"Accept": "application/json"},
    )
    with urlrequest.urlopen(req, timeout=_CATALOGUE_TIMEOUT_SECONDS) as resp:  # noqa: S310 # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected # nosec B310
        raw = resp.read().decode("utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise OpenRouterError("OpenRouter model catalogue is not an object")
    return parsed
