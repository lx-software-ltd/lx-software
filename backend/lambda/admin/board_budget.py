"""Executive Board: model selection, daily budget guard and usage accounting."""

from __future__ import annotations

import contextvars
import json
import os
import time
from collections.abc import Callable
from typing import Any

import board_store
import linkedin_reasoning
import openrouter_client
import openrouter_usage
from admin_runtime import _get_secretsmanager_client
from contract_constants import BOARD_MAX_DAILY_BUDGET_USD
from http_common import _log_event
from openrouter_message import OpenRouterError, strip_code_fences

_now = time.monotonic
force_think: contextvars.ContextVar[bool] = contextvars.ContextVar("board_force_think", default=False)

DEFAULT_CHAT_MODEL = "openai/gpt-4.1-mini"
DEFAULT_STANDUP_MODEL = "openai/gpt-4.1-mini"
DEFAULT_DEEP_DIVE_MODEL = "anthropic/claude-sonnet-4"
DEFAULT_STRATEGY_MODEL = DEFAULT_DEEP_DIVE_MODEL
DEFAULT_MEMO_MODEL = DEFAULT_DEEP_DIVE_MODEL
MODEL_KINDS = ("chat", "standup", "deepDive", "strategy", "memo")


class BudgetExceeded(RuntimeError):
    """Daily spend cap reached; refuse new work until tomorrow (UTC)."""


def model_for(kind: str, settings: dict[str, Any]) -> str:
    override = str((settings.get("models") or {}).get(kind) or "").strip()
    if override:
        return override
    env_name = {
        "chat": "BOARD_CHAT_MODEL",
        "standup": "BOARD_MEETING_MODEL",
        "deepDive": "BOARD_DEEP_DIVE_MODEL",
        "strategy": "BOARD_STRATEGY_MODEL",
        "memo": "BOARD_MEMO_MODEL",
    }.get(kind, "BOARD_CHAT_MODEL")
    from_env = (os.environ.get(env_name) or "").strip()
    if from_env:
        return from_env
    return {
        "chat": DEFAULT_CHAT_MODEL,
        "standup": DEFAULT_STANDUP_MODEL,
        "deepDive": DEFAULT_DEEP_DIVE_MODEL,
        "strategy": DEFAULT_STRATEGY_MODEL,
        "memo": DEFAULT_MEMO_MODEL,
    }.get(kind, DEFAULT_CHAT_MODEL)


def public_models(settings: dict[str, Any]) -> dict[str, str]:
    return {kind: model_for(kind, settings) for kind in MODEL_KINDS}


def fallback_models_for(model: str, settings: dict[str, Any] | None = None) -> list[str]:
    """Stack and board models to try when the primary is rate-limited or down.

    Cheap DeepSeek endpoints often share one upstream pool (a 429 from
    StreamLake is typical). OpenRouter only fails over to another *model*
    when ``models`` is set, so board calls always include the stack defaults.
    """
    candidates: list[str] = []
    if isinstance(settings, dict):
        for kind in ("chat", "standup", "deepDive"):
            candidates.append(model_for(kind, settings))
    candidates.extend(
        [
            (os.environ.get("BOARD_CHAT_MODEL") or "").strip(),
            (os.environ.get("BOARD_MEETING_MODEL") or "").strip(),
            (os.environ.get("BOARD_DEEP_DIVE_MODEL") or "").strip(),
            DEFAULT_CHAT_MODEL,
            DEFAULT_STANDUP_MODEL,
            DEFAULT_DEEP_DIVE_MODEL,
        ]
    )
    return openrouter_client.normalize_fallback_models(model, candidates)


def daily_budget_usd(settings: dict[str, Any]) -> float:
    try:
        value = float(settings.get("dailyBudgetUsd") or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    return max(0.0, min(float(BOARD_MAX_DAILY_BUDGET_USD), value))


def check_budget(table: Any, settings: dict[str, Any]) -> dict[str, Any]:
    """Return today's usage; raise BudgetExceeded when the cap is reached."""
    usage = board_store.load_usage_day(table)
    cap = daily_budget_usd(settings)
    if cap > 0 and usage["cost"] >= cap:
        _log_event(
            "warning",
            tag="board_budget_refused",
            spent_usd=round(usage["cost"], 4),
            cap_usd=cap,
        )
        raise BudgetExceeded(
            f"Daily board budget of USD {cap:.2f} is exhausted "
            f"(spent USD {usage['cost']:.2f} today). Raise the cap in settings or try tomorrow."
        )
    return usage


# Low effort is a level every reasoning catalogue accepts or rejects cleanly.
# A token cap on the trace is not: several models turn it into an effort, or ignore it.
_LOW_EFFORT = {"effort": "low", "exclude": True}
CUT_OFF_RETRY_TOKENS = 6000


def phase_thinks(mode: str, phase: str, purpose: str = "") -> bool:
    """Challenge, deep-dive minutes, and the strategy chair phases."""
    if purpose == "strategy" and phase in ("agenda", "positions", "challenge", "synthesis"):
        return True
    if phase == "challenge":
        return True
    return phase == "synthesis" and str(mode or "") == "deepDive"


def completion_limit(think: bool, answer_tokens: int) -> int:
    """Answer budget, plus one trace headroom when this call is allowed to think."""
    extra = linkedin_reasoning.REASONING_HEADROOM if think else 0
    return int(answer_tokens) + extra


def phase_budget(mode: str, phase: str, answer_tokens: int, purpose: str = "") -> dict[str, Any]:
    """`max_tokens` and `think` for one meeting phase. The log tag is not involved."""
    think = phase_thinks(mode, phase, purpose)
    return {"max_tokens": completion_limit(think, answer_tokens), "think": think}


def _reasoning_unsupported(exc: OpenRouterError) -> bool:
    """True when the provider rejected the reasoning field itself."""
    if exc.status != 400:
        return False
    text = f"{exc} {exc.body}".lower()
    return any(
        needle in text
        for needle in (
            "does not support reasoning",
            "reasoning is not supported",
            "not support reasoning",
            "unknown parameter",
            "unrecognized parameter",
            "unsupported parameter",
        )
    )


def _json_object_text(text: str) -> str:
    """The JSON object or array, or empty when the text is a thought.

    A trace that merely starts with ``[`` is dropped. A value that parses
    is kept, including one that follows a short preface.
    """
    return _json_blob(strip_code_fences(text).strip())


def _json_blob(cleaned: str) -> str:
    candidates: list[tuple[int, str]] = []
    start_obj = cleaned.find("{")
    end_obj = cleaned.rfind("}")
    if start_obj >= 0 and end_obj > start_obj:
        candidates.append((start_obj, cleaned[start_obj : end_obj + 1]))
    start_arr = cleaned.find("[")
    end_arr = cleaned.rfind("]")
    if start_arr >= 0 and end_arr > start_arr:
        candidates.append((start_arr, cleaned[start_arr : end_arr + 1]))
    for _start, blob in sorted(candidates):
        try:
            parsed = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, (dict, list)):
            return blob
    return ""


def _allowance(max_tokens: int | None, *, mandatory: bool) -> int | None:
    """The caller's ceiling, plus a short trace when the model must think."""
    if max_tokens is None or not mandatory:
        return max_tokens
    return int(max_tokens) + linkedin_reasoning.REASONING_HEADROOM


def _retry_reasoning(
    model: str,
    reasoning: dict[str, Any],
    tokens: int | None,
    max_tokens: int | None,
    already_mandatory: bool,
    exc: OpenRouterError,
    send: Callable[..., openrouter_client.ChatCompletion],
) -> openrouter_client.ChatCompletion:
    """One lowest-effort retry, then one adjustment, inside the caller's deadline."""
    nxt = linkedin_reasoning.policy_after_rejection(model, reasoning, exc)
    if nxt is None:
        raise exc
    required = reasoning.get("enabled") is False and linkedin_reasoning.disabled_was_rejected(exc)
    _log_event(
        "warning",
        tag="board_reasoning_required" if required else "board_reasoning_adjusted",
        model=model,
    )
    if nxt.mandatory and not already_mandatory:
        tokens = _allowance(max_tokens, mandatory=True)
    payload = dict(nxt.reasoning)
    try:
        return send(payload, tokens, first=False)
    except OpenRouterError as retry_exc:
        adjusted = linkedin_reasoning.policy_after_rejection(model, payload, retry_exc)
        if adjusted is None:
            raise retry_exc
        _log_event("warning", tag="board_reasoning_adjusted", model=model)
        return send(dict(adjusted.reasoning), tokens, first=False)


def board_completion(
    *,
    table: Any,
    messages: list[dict[str, Any]],
    model: str,
    timeout: int,
    json_mode: bool = False,
    temperature: float | None = 0.4,
    max_tokens: int | None = None,
    max_retries: int = 1,
    tag: str = "board_completion",
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict[str, Any] | None = None,
    usage_sink: Callable[[dict[str, Any]], None] | None = None,
    fallback_models: list[str] | None = None,
    settings: dict[str, Any] | None = None,
    wall_clock_seconds: float | None = None,
    think: bool = False,
) -> openrouter_client.ChatCompletion:
    """One board LLM call with usage recorded against today's budget.

    ``wall_clock_seconds`` is the hard abort for staff steps (their remaining
    Lambda budget); other callers leave it unset.
    """
    if fallback_models is None:
        fallback_models = fallback_models_for(model, settings)
    started = _now()
    limit = float(timeout)
    if wall_clock_seconds is not None:
        limit = min(limit, float(wall_clock_seconds))
    deadline = started + max(1.0, limit)
    policy = linkedin_reasoning.policy_for(model)
    # A mandatory model already thinks at its lowest effort. Adding the headroom
    # again would stack it on the caller's allowance.
    think = bool(think) or force_think.get()
    optional = think and not policy.mandatory
    if think:
        reasoning = dict(_LOW_EFFORT if optional else policy.reasoning)
        tokens = max_tokens
    else:
        reasoning = dict(policy.reasoning)
        tokens = _allowance(max_tokens, mandatory=policy.mandatory)
    last_payload = reasoning
    last_tokens = tokens

    def send(payload: dict[str, Any], call_tokens: int | None, *, first: bool) -> openrouter_client.ChatCompletion:
        nonlocal last_payload, last_tokens
        last_payload = payload
        last_tokens = call_tokens
        left = max(1.0, deadline - _now())
        return openrouter_client.chat_completion(
            messages=messages,
            model=model,
            secrets_client=_get_secretsmanager_client(),
            timeout=timeout if first else max(1, int(left)),
            json_mode=json_mode,
            temperature=temperature,
            max_tokens=call_tokens,
            include_usage=True,
            deny_data_collection=True,
            max_retries=max_retries,
            tools=tools,
            tool_choice=tool_choice,
            service=openrouter_client.SERVICE_EXECUTIVE_BOARD,
            owner=board_store.BOARD_KEY,
            fallback_models=fallback_models,
            wall_clock_seconds=wall_clock_seconds if first else left,
            reasoning=payload,
        )

    try:
        completion = send(reasoning, tokens, first=True)
    except OpenRouterError as exc:
        if optional and _reasoning_unsupported(exc):
            _log_event("warning", tag="board_reasoning_unavailable", model=model)
            try:
                completion = send(dict(linkedin_reasoning.REASONING_OFF), max_tokens, first=False)
            except OpenRouterError as off_exc:
                completion = _retry_reasoning(
                    model, dict(linkedin_reasoning.REASONING_OFF), max_tokens, max_tokens, False, off_exc, send
                )
        else:
            completion = _retry_reasoning(model, reasoning, tokens, max_tokens, policy.mandatory, exc, send)
    if (
        think
        and str(completion.finish_reason or "") == "length"
        and (last_tokens is None or int(last_tokens) < CUT_OFF_RETRY_TOKENS)
    ):
        retry = send(last_payload, CUT_OFF_RETRY_TOKENS, first=False)
        retry.usage = openrouter_client.add_usage(completion.usage, retry.usage)
        completion = retry
    if think and json_mode:
        completion.text = _json_object_text(completion.text)
    try:
        board_store.add_usage_day(table, completion.usage)
    except Exception as exc:  # pragma: no cover - accounting must not break the call
        _log_event("warning", tag="board_usage_record_failed", error=str(exc)[:200])
    try:
        openrouter_usage.add_usage_day(
            table,
            service=openrouter_client.SERVICE_EXECUTIVE_BOARD,
            owner=board_store.BOARD_KEY,
            usage=completion.usage,
        )
    except Exception as exc:  # pragma: no cover - accounting must not break the call
        _log_event("warning", tag="openrouter_usage_record_failed", error=str(exc)[:200])
    if usage_sink is not None:
        try:
            usage_sink(completion.usage)
        except Exception as exc:  # pragma: no cover - staff accounting must not break the call
            _log_event("warning", tag="board_usage_sink_failed", error=str(exc)[:200])
    _log_event(
        "info",
        tag=tag,
        model=completion.model,
        prompt_tokens=completion.usage.get("promptTokens"),
        completion_tokens=completion.usage.get("completionTokens"),
        cost_usd=completion.usage.get("cost"),
        tool_calls=len(completion.tool_calls),
    )
    return completion
