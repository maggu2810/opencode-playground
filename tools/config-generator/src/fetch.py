"""HTTP fetchers for LiteLLM proxy endpoints."""

from __future__ import annotations

import re
import sys
from typing import Any

import httpx

# Matches LiteLLM flags like "supports_low_reasoning_effort" -> "low".
_REASONING_EFFORT_FLAG = re.compile(r"^supports_([a-z]+)_reasoning_effort$")


# LiteLLM's advertisement order (`REASONING_EFFORT` in `litellm/types`).
_EFFORT_ORDER = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]


def _extract_reasoning_efforts(*sources: dict[str, Any] | None) -> list[str] | None:
    """Reasoning-effort levels of one deployment, for LiteLLM versions whose
    `/public/model_hub` does not report `supported_reasoning_efforts` yet.

    Mirrors LiteLLM's `resolve_supported_reasoning_efforts`
    (`litellm_core_utils/reasoning_effort_capability.py`); kept in sync with
    `extractReasoningEfforts()` in the oclitellmac plugin's `fetch.ts`:

    - `supports_reasoning: false` -> [] (none).
    - An explicit `reasoning_effort_levels` list wins whole.
    - Without any `supports_<level>_reasoning_effort` flag -> None (unknown).
    - Otherwise medium/high unconditional, minimal/low opt-out (dropped only
      on an explicit false), every other level opt-in (including `none`,
      which LiteLLM treats as opt-out except for Azure's gpt-5 family).
    """
    merged: dict[str, Any] = {}
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key, value in source.items():
            if value is not None and merged.get(key) is None:
                merged[key] = value
    if merged.get("supports_reasoning") is False:
        return []
    flags: dict[str, bool] = {}
    for key, value in merged.items():
        match = _REASONING_EFFORT_FLAG.match(key)
        if match and isinstance(value, bool):
            flags[match.group(1)] = value
    if merged.get("supports_reasoning") is not True and not flags:
        return None
    declared = merged.get("reasoning_effort_levels")
    if isinstance(declared, list):
        return list(dict.fromkeys(level for level in declared if isinstance(level, str)))
    if not flags:
        return None
    allowed = {"medium", "high"}
    allowed.update(level for level in ("minimal", "low") if flags.get(level) is not False)
    allowed.update(level for level, supported in flags.items() if supported and level not in ("minimal", "low"))
    return [level for level in _EFFORT_ORDER if level in allowed] + sorted(
        level for level in allowed if level not in _EFFORT_ORDER
    )


_LIMIT_FIELDS = ("max_input_tokens", "max_output_tokens", "max_tokens")
_LIST_FIELDS = ("supported_openai_params", "supports_reasoning_efforts")


def merge_deployments(infos: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine the /v1/model/info entries of the deployments behind one model name.

    Mirrors mergeDeployments in plugins/oclitellmac/server/src/fetch.ts: a request may reach any
    deployment, so a supports_* flag is True only when every deployment reports True (False when
    some report it), a token limit is the smallest, a parameter or effort list keeps what every
    reporting deployment lists, and a cost is the highest. Other fields come from the first one.
    """
    if len(infos) == 1:
        return infos[0]
    merged: dict[str, Any] = {}
    for info in infos:
        for key, value in info.items():
            if merged.get(key) is None:
                merged[key] = value
    for key in list(merged):
        values = [info[key] for info in infos if info.get(key) is not None]
        if not values:
            continue
        if key.startswith("supports_") and all(isinstance(v, bool) for v in values):
            merged[key] = len(values) == len(infos) and all(values)
        elif key in _LIMIT_FIELDS and all(_is_number(v) for v in values):
            merged[key] = min(values)
        elif key.endswith("_cost") or "_cost_per_" in key:
            if all(_is_number(v) for v in values):
                merged[key] = max(values)
        elif key in _LIST_FIELDS and all(isinstance(v, list) for v in values):
            merged[key] = [item for item in values[0] if all(item in other for other in values)]
    return merged


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def fetch_model_hub(base_url: str, timeout: float = 30.0) -> list[dict[str, Any]]:
    """Fetch /public/model_hub — returns a plain list, no auth required."""
    url = f"{base_url.rstrip('/')}/public/model_hub"
    try:
        response = httpx.get(url, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        # The endpoint returns a plain JSON array, not {"data": [...]}.
        if isinstance(data, list):
            return data
        # Defensive: some proxy versions may wrap in {"data": [...]}.
        if isinstance(data, dict):
            return data.get("data", [])
        return []
    except httpx.HTTPError as e:
        print(f"Warning: Failed to fetch /public/model_hub: {e}", file=sys.stderr)
        return []


def fetch_model_info(
    base_url: str, bearer: str, timeout: float = 60.0
) -> dict[str, dict[str, Any]]:
    """Fetch /v1/model/info (auth required).

    Returns a dict keyed by model alias (item["key"] or item["model_name"])
    whose values are the nested model_info sub-objects containing capability
    flags and extended cost fields.
    """
    url = f"{base_url.rstrip('/')}/v1/model/info"
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {bearer}"},
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        groups: dict[str, list[dict[str, Any]]] = {}
        for item in data.get("data", []):
            key = item.get("key") or item.get("model_name") or ""
            if not key:
                continue
            info = dict(item.get("model_info") or {})
            efforts = _extract_reasoning_efforts(info, item.get("litellm_params"))
            if efforts is not None:
                info["supports_reasoning_efforts"] = efforts
            groups.setdefault(key, []).append(info)
        return {key: merge_deployments(infos) for key, infos in groups.items()}
    except httpx.HTTPError as e:
        print(f"Warning: Failed to fetch /v1/model/info: {e}", file=sys.stderr)
        return {}
