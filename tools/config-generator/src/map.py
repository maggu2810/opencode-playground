"""Field mapping helpers for LiteLLM to OpenCode ModelConfig translation."""

from __future__ import annotations

from typing import Any

# LiteLLM reports input_cost_per_token / output_cost_per_token (and the
# cache / extended-context variants) in USD per single token. OpenCode's
# cost.input / cost.output ModelConfig fields are USD per **million**
# tokens — packages/opencode/src/session/session.ts divides token counts by
# this same constant before multiplying by the cost fields. Without this
# conversion, every displayed/tracked cost would be 1,000,000x too low.
#
# See docs/litellm-integration/field-coverage-comparison.md §2a
# ("Cost unit conversion") for the full rationale.
USD_PER_TOKEN_TO_PER_MILLION = 1_000_000


def _get_first(*sources: tuple[dict[str, Any], str]) -> Any:
    """Return the first non-None value from (dict, key) pairs."""
    for d, k in sources:
        v = d.get(k)
        if v is not None:
            return v
    return None


def _reported(info: Any, hub: Any) -> bool:
    """A /v1/model/info flag (merged across deployments), else the model hub's any-deployment flag."""
    return info if isinstance(info, bool) else bool(hub)


def map_flags(hub: dict[str, Any], info: dict[str, Any]) -> dict[str, bool]:
    """Map LiteLLM capability flags to flat OpenCode ModelConfig boolean fields.

    OpenCode ModelConfig fields (packages/core/src/v1/config/provider.ts —
    see docs/litellm-integration/source-map.md for the exact commit):
        tool_call   — supports_function_calling / supports_parallel_function_calling
        attachment  — supports_vision (image input)
        reasoning   — supports_reasoning

    `temperature` is not a flag here; see map_temperature().

    'interleaved' is intentionally omitted: there is no reliable LiteLLM
    source for which provider-specific field name reasoning text should be
    routed to (see docs/litellm-integration/field-coverage-comparison.md §2a).
    """
    tool_call = _reported(
        info.get("supports_function_calling"),
        hub.get("supports_function_calling") or hub.get("supports_parallel_function_calling"),
    )
    attachment = _reported(info.get("supports_vision"), hub.get("supports_vision"))
    reasoning = _reported(info.get("supports_reasoning"), hub.get("supports_reasoning"))
    return {
        "tool_call": tool_call,
        "attachment": attachment,
        "reasoning": reasoning,
    }


def supported_params(hub: dict[str, Any], info: dict[str, Any]) -> list[str] | None:
    """The OpenAI request parameters LiteLLM accepts for this model, or None.

    The /v1/model/info value holds for every deployment (merge_deployments); the model-hub
    list is the last deployment's and defaults to [], so an empty list means unknown.
    """
    for value in (info.get("supported_openai_params"), hub.get("supported_openai_params")):
        if isinstance(value, list) and value:
            return value
    return None


def map_temperature(hub: dict[str, Any], info: dict[str, Any]) -> bool | None:
    """Whether the model accepts a sampling temperature; None when unknown."""
    params = supported_params(hub, info)
    return None if params is None else "temperature" in params


def map_display_name(info: dict[str, Any]) -> str | None:
    """An operator-set `model_info.display_name`, if it is a usable label."""
    name = info.get("display_name")
    return name.strip() or None if isinstance(name, str) else None


def resolve_efforts(hub: dict[str, Any], info: dict[str, Any]) -> list[str] | None:
    """Reasoning-effort levels for the model group: LiteLLM's own
    `supported_reasoning_efforts` from `/public/model_hub` when present
    (including an empty list), otherwise the per-deployment fallback from
    `fetch.py`.
    """
    hub_efforts = hub.get("supported_reasoning_efforts")
    if isinstance(hub_efforts, list):
        return hub_efforts
    info_efforts = info.get("supports_reasoning_efforts")
    return info_efforts if isinstance(info_efforts, list) else None


def map_modalities(hub: dict[str, Any], info: dict[str, Any]) -> dict[str, list[str]]:
    """Build modalities.{input,output} arrays from LiteLLM capability flags.

    Input modalities:
        text   — always present for chat models
        image  — supports_vision  (hub or info)
        audio  — supports_audio_input  (info only)
        pdf    — supports_pdf_input    (info only)
        video  — no LiteLLM source; omitted

    Output modalities:
        text   — always present
        audio  — supports_audio_output (info only)
        image/video/pdf — no LiteLLM source; omitted
    """
    inputs: list[str] = ["text"]
    outputs: list[str] = ["text"]

    if _reported(info.get("supports_vision"), hub.get("supports_vision")):
        inputs.append("image")
    if info.get("supports_audio_input"):
        inputs.append("audio")
    if info.get("supports_pdf_input"):
        inputs.append("pdf")

    if info.get("supports_audio_output"):
        outputs.append("audio")

    return {"input": inputs, "output": outputs}


def map_cost(hub: dict[str, Any], info: dict[str, Any]) -> dict[str, Any] | None:
    """Map LiteLLM cost fields to OpenCode ModelConfig cost struct.

    OpenCode requires both cost.input and cost.output; if either is missing
    from both sources, the whole cost block is omitted.

    Schema (packages/core/src/v1/config/provider.ts — see
    docs/litellm-integration/source-map.md for the exact commit):
        cost.input          number   required
        cost.output         number   required
        cost.cache_read     number?  optional
        cost.cache_write    number?  optional
        cost.context_over_200k.input    number   (required inside the sub-struct)
        cost.context_over_200k.output   number   (required inside the sub-struct)
        cost.context_over_200k.cache_read  number?
        cost.context_over_200k.cache_write number?

    All values are converted from LiteLLM's USD-per-single-token convention
    to OpenCode's USD-per-million-token convention — see
    USD_PER_TOKEN_TO_PER_MILLION above and
    docs/litellm-integration/field-coverage-comparison.md §2a.
    """
    input_cost = _get_first((info, "input_cost_per_token"), (hub, "input_cost_per_token"))
    output_cost = _get_first((info, "output_cost_per_token"), (hub, "output_cost_per_token"))

    if input_cost is None or output_cost is None:
        return None

    cost: dict[str, Any] = {
        "input": input_cost * USD_PER_TOKEN_TO_PER_MILLION,
        "output": output_cost * USD_PER_TOKEN_TO_PER_MILLION,
    }

    # Optional cache costs — only available from /v1/model/info.
    cache_read = _get_first(
        (info, "cache_read_input_token_cost"),
        (hub, "cache_read_input_token_cost"),
    )
    cache_write = _get_first(
        (info, "cache_creation_input_token_cost"),
        (hub, "cache_creation_input_token_cost"),
    )
    if cache_read is not None:
        cost["cache_read"] = cache_read * USD_PER_TOKEN_TO_PER_MILLION
    if cache_write is not None:
        cost["cache_write"] = cache_write * USD_PER_TOKEN_TO_PER_MILLION

    # Extended context cost tier. The opencode.jsonc schema only has a 200k tier, so only
    # LiteLLM's `*_above_200k_tokens` prices fill it; other thresholds (100k, 128k, 272k)
    # cannot be expressed there. The TypeScript plugin maps every threshold (mapCostTiers).
    def over(field: str) -> Any:
        return _get_first((info, f"{field}_above_200k_tokens"), (hub, f"{field}_above_200k_tokens"))

    input_over = over("input_cost_per_token")
    output_over = over("output_cost_per_token")
    if input_over is not None or output_over is not None:
        tier: dict[str, Any] = {
            "input": (input_over if input_over is not None else input_cost) * USD_PER_TOKEN_TO_PER_MILLION,
            "output": (output_over if output_over is not None else output_cost) * USD_PER_TOKEN_TO_PER_MILLION,
        }
        for key, field in (("cache_read", "cache_read_input_token_cost"), ("cache_write", "cache_creation_input_token_cost")):
            value = over(field)
            if value is not None:
                tier[key] = value * USD_PER_TOKEN_TO_PER_MILLION
            elif key in cost:
                tier[key] = cost[key]
        cost["context_over_200k"] = tier

    return cost


def map_variants(hub: dict[str, Any], info: dict[str, Any]) -> dict[str, dict[str, str]] | None:
    """Build the OpenCode `variants` map from the resolved reasoning-effort
    levels (see resolve_efforts()).

    Returns None (rather than an empty dict) when no levels are reported, so
    callers can omit the `variants` key entirely.
    """
    efforts = resolve_efforts(hub, info)
    if not efforts:
        return None
    return {effort: {"reasoningEffort": effort} for effort in efforts}


def map_limit(hub: dict[str, Any], info: dict[str, Any]) -> dict[str, Any] | None:
    """Map LiteLLM token limits to OpenCode ModelConfig limit struct.

    OpenCode requires both limit.context and limit.output; if either is
    absent from both sources, the whole limit block is omitted.

    Schema (packages/core/src/v1/config/provider.ts — see
    docs/litellm-integration/source-map.md for the exact commit):
        limit.context   number   required
        limit.input     number?  optional (set to same value as context)
        limit.output    number   required
    """
    max_context = _get_first(
        (info, "max_input_tokens"),
        (hub, "max_input_tokens"),
    )
    max_output = _get_first(
        (info, "max_output_tokens"),
        (info, "max_tokens"),
        (hub, "max_output_tokens"),
        (hub, "max_tokens"),
    )

    if max_context is None or max_output is None:
        return None

    return {
        "context": int(max_context),
        "input": int(max_context),
        "output": int(max_output),
    }
