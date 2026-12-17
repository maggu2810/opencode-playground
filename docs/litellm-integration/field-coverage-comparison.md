# OpenCode × LiteLLM — Field Coverage Reference

Reference commits for all repos compared below are tracked in
[source-map.md](source-map.md) — do not duplicate commit SHAs or dates here.
Four implementations are compared:

| Label | What it is |
|---|---|
| **BlakeHastings** | `repos/opencode-litellm@BlakeHastings/src/index.ts` — v1 plugin API, `config` + `auth` + `chat.params` hooks |
| **yuseferi** | `repos/opencode-litellm@yuseferi/src/plugin/` — OpenCode 1 (`provider.models` hook) and OpenCode 2 (`src/plugin/v2.ts`) entrypoints. §1–§7 describe its OpenCode 1 path at an older pin; for its current features, see §9 |
| **playground-gen** | `tools/config-generator/src/generate.py` — generates static `opencode.jsonc` for one configurable provider |
| **oclitellmac-server** | `plugins/oclitellmac/server/src/` — multi-endpoint auto-config plugin (V2 plugin API, `ctx.provider.transform`) + budget tracking |

---

## 1. Provider-level fields

Source of truth: `packages/core/src/v1/config/provider.ts` (`Info` schema).

| Field | OpenCode uses it for | BlakeHastings | yuseferi | playground-gen | oclitellmac-server |
|---|---|---|---|---|---|
| `npm` | Selects the AI SDK adapter package | `"@ai-sdk/openai-compatible"` | `"@ai-sdk/openai-compatible"` (chat) / `"@ai-sdk/openai"` (responses) | `"@ai-sdk/openai-compatible"` | `package`: `"@opencode/ai/providers/openai-compatible"` (Claude models: `@opencode/ai/providers/anthropic` per model) — registered as a V2 definition, not an `npm` config field |
| `name` | Display name in UI | `"LiteLLM"` | not set¹ | configurable via `--provider-name` | from `server.json` `providerName` field |
| `options.baseURL` | API endpoint for all requests | `${rootURL}/v1` | read from provider config or env | `${base_url}/v1` | from `server.json` `baseUrl` field + `/v1` |
| `options.apiKey` | Bearer token sent with every request | injected at runtime from auth store | read from provider config or `LITELLM_API_KEY` env | **omitted** — user sets it | from `server.json` `apiKey` field (`{file:}` / `{env:}` resolved by the plugin) |
| `options.litellmProxy` | Removed from OpenCode upstream — no longer read at all (see §1a below) | **not set** | **not set** | **not set** | **not set** |
| `options.timeout` | Request timeout (default 300 000 ms) | **not set** | **not set** | set via `--timeout-ms` | set via `providerOptions.timeout` |
| `options.chunkTimeout` | SSE chunk timeout | **not set** | **not set** | set via `--chunk-timeout-ms` | set via `providerOptions.chunkTimeout` |
| `options.headerTimeout` | Time to wait for response headers (opencode-specific; defaults to 10s for OpenAI-compatible SDKs) | **not set** | **not set** | set via `--header-timeout-ms` | set via `providerOptions.headerTimeout` |
| `options.setCacheKey` | Enable `promptCacheKey` per-session | **not set** | **not set** | set via `--set-cache-key` | set via `providerOptions.setCacheKey` |
| `api` | Override API URL entirely | **not set** | **not set** | **not set** | **not set** |
| `id` | Provider identifier override | **not set** | **not set** | **not set** | **not set** |
| `env` | Env var names OpenCode checks for the API key | **not set** | **not set** | **not set** | **not set** (V2 providers carry the key in `settings.apiKey`) |
| `whitelist` | Restrict visible models to a named subset | **not set** | **not set** | **not set** | **not set** |
| `blacklist` | Hide specific models from the model picker | **not set** | **not set** | set — non-chat model IDs by default; see §4 | non-chat models selected via `buildBlacklist()` and registered with `enabled: false`; see §4 |
| `models` | Per-model config overrides | set (see §2) | set dynamically via `provider.models` hook | set statically in JSONC | fetched from `/public/model_hub` + `/v1/model/info` |

¹ yuseferi's `LiteLLMPlugin` and `LiteLLMResponsesPlugin` use the `provider.models` hook — the provider shell (`npm`, `name`, `options.*`) must be declared by the user in their own `opencode.json`. The plugin only populates the `models` map.

### 1a. `litellmProxy` — removed upstream, no longer used

Earlier opencode releases (before `v1.15.2`) supported a `litellmProxy: true`
provider option: when set (or when the provider/API ID heuristically
contained `"litellm"`), OpenCode injected a dummy `_noop` tool into requests
that had tool-call history but no active tools, working around an Anthropic
tool-call validation error some LiteLLM proxy versions raised.

This workaround was removed entirely in opencode
[PR #26819](https://github.com/anomalyco/opencode/pull/26819) ("remove
LiteLLM workarounds ported upstream, requires LiteLLM v1.85.0-rc.2+") — the
validation issue was fixed natively in LiteLLM itself. On the opencode
version this integration targets (see [source-map.md](source-map.md)), the
`litellmProxy` option and `_noop` injection no longer exist in the source at
all, so setting it in provider config has **no effect**.

**Implication for `oclitellmac`**: the plugin does not set `litellmProxy` and
does not need to. Users must run **LiteLLM ≥ v1.85.0-rc.2** for correct
tool-call-history behavior with Anthropic models — this is now a LiteLLM-side
requirement, not something opencode or this plugin can work around.

BlakeHastings and yuseferi never set this option (they relied on the
provider-ID heuristic, which was also removed with the rest of the
workaround); no change was needed on their side.

---

## 2. Model-level fields

Two distinct schemas exist and must not be confused:

| Schema | Location | Used by |
|---|---|---|
| **`ModelConfig`** (user config) | `packages/core/src/v1/config/provider.ts` `Model` schema | Written into `opencode.jsonc` / injected by `config` hook. OpenCode merges this over the runtime model. |
| **`ModelsDev.Model`** (runtime / models.dev) | `packages/opencode/src/provider/models.ts` `Model` schema | The full runtime model object. Populated from `models.dev` API, then overridden by `ModelConfig`. |
| **`Provider.Model`** (V2 plugin return type) | `@opencode-ai/sdk/v2` `Model` type | Returned by `provider.models` hook. This **is** the runtime model — it must be complete. |

The yuseferi plugin builds `Provider.Model` objects directly (see `build-model.ts`). The other two write `ModelConfig` objects into the config file which OpenCode merges on top of models.dev data.

### 2a. `ModelConfig` fields (config file / config hook)

Source: `packages/core/src/v1/config/provider.ts` `Model` schema.

| Field | Runtime effect | BlakeHastings | yuseferi¹ | playground-gen | oclitellmac-server |
|---|---|---|---|---|---|
| `id` | Model identifier sent to the API | **not set** | set to LiteLLM model id | set to `model_group` | set to `model_group` |
| `name` | Display name in model picker | set to LiteLLM model id | set via `formatModelName()` | set to `model_group` | set to `model_group` |
| `family` | Model family grouping | **not set** | **not set** | **not set** | **not set** |
| `release_date` | Used by `transform.ts` for reasoning-effort date gating | **not set** | `""` (hardcoded) | **not set** | **not set** |
| `tool_call` | `transform.ts`: controls whether tools are offered | **not set** | set (`supports_function_calling`) | set when truthy | set when truthy (hub or info) |
| `attachment` | `transform.ts` `unsupportedParts`: gates image/file pass-through | **not set** | set (`supports_vision`) | set when truthy | set when truthy (hub or info) |
| `reasoning` | `transform.ts` `variants()`: enables reasoning-effort variants; `options()`: enables thinking config | **not set** | `false` (hardcoded) | set when truthy | set when truthy (hub or info) |
| `temperature` | `llm.ts`: gates whether temperature is sent to the API | **not set** | `true` when `supported_openai_params` lists it | `true`/`false` from `supported_openai_params`, unset when unknown | `capabilities.temperature`: `true`/`false` from `supported_openai_params`, unset when unknown |
| `interleaved` | `transform.ts` `normalizeMessages()`: routes reasoning text to provider-specific field | **not set** | **not set** | **not set** | **not set** — no reliable LiteLLM source; schema now also accepts a bare field-name string (opencode `a1ab489e6`), left as future work |
| `cost.input` | Cost display; token-spend tracking (USD per **million** tokens — see conversion note below) | **not set** | `0` (hardcoded pre-`f7a20e0`; fixed in yuseferi `907b496`, see [source-map.md](source-map.md)) | set from hub or model/info, converted from per-token to per-million | set from hub or model/info, converted from per-token to per-million |
| `cost.output` | Cost display; token-spend tracking (USD per **million** tokens) | **not set** | same as `cost.input` | set from hub or model/info, converted from per-token to per-million | set from hub or model/info, converted from per-token to per-million |
| `cost.cache_read` | Cache read cost display | **not set** | **not set** | set from `/v1/model/info` if `--bearer`, converted | set from `/v1/model/info`, converted |
| `cost.cache_write` | Cache write cost display | **not set** | **not set** | set from `/v1/model/info` if `--bearer`, converted | set from `/v1/model/info`, converted |
| `cost.context_over_200k.input` | Extended-context tier cost display | **not set** | **not set** | set from `*_above_200k_tokens` (model/info, else hub), converted; other thresholds have no v1 field | V2: one cost tier per `*_above_<N>k_tokens` threshold, at N * 1000 tokens |
| `cost.context_over_200k.output` | Extended-context tier cost display | **not set** | **not set** | set from `*_above_200k_tokens` (model/info, else hub), converted | V2: as above |
| `limit.context` | Context window; compaction trigger | **not set** | set (`max_input_tokens ?? 0`) | set from hub or model/info | set from hub or model/info |
| `limit.input` | Input token limit | **not set** | set (`max_input_tokens`) | set (same as context) | set (same as context) |
| `limit.output` | `transform.ts` `maxOutputTokens()`: caps output tokens per request; `variants()`: Anthropic thinking budget | **not set** | set (`max_output_tokens ?? 0`) | set from hub or model/info | set from hub or model/info |
| `modalities.input` | `transform.ts` `unsupportedParts()`: substitutes error text for unsupported file types | **not set** | **not set**² | set (`text` always; `image`/`audio`/`pdf` from capability flags) | set (`text` always; `image`/`audio`/`pdf` from info) |
| `modalities.output` | (informational) | **not set** | **not set**² | set (`text` always; `audio` from model/info) | set (`text` always; `audio` from info) |
| `experimental` | (reserved for future use) | **not set** | **not set** | **not set** | **not set** |
| `status` | UI badge (`alpha`/`beta`/`deprecated`/`active`, widened to include `active` in opencode `00c324829`) | **not set** | **not set** | set to `"active"` for all discovered chat models | set to `"active"` for all discovered chat models |
| `options` | Per-model provider options bag | **not set** | `{}` (hardcoded) | **not set** | **not set** |
| `headers` | Per-model custom HTTP headers | **not set** | `{}` (hardcoded) | **not set** | **not set** |
| `variants` | Reasoning-effort variants (low/medium/high/…) | **not set** | set from `supports_<level>_reasoning_effort` flags (yuseferi `34db713`, see [source-map.md](source-map.md)) | set from `supports_<level>_reasoning_effort` flags in `/v1/model/info` | set from `supports_<level>_reasoning_effort` flags in `/v1/model/info` |
| `provider.npm` | Override AI SDK package per model | **not set** | **not set** | **not set** | **not set** |
| `provider.api` | Override API URL per model | **not set** | **not set** | **not set** | **not set** |

#### Cost unit conversion

LiteLLM's `input_cost_per_token` / `output_cost_per_token` (and their cache
and extended-context variants) are USD per **single** token. OpenCode's
`cost.input` / `cost.output` config fields are USD per **million** tokens —
`packages/opencode/src/session/session.ts` divides token counts by
`1_000_000` before multiplying by the cost fields. Both `playground-gen` and
`oclitellmac-server` multiply every LiteLLM per-token cost value by
`1_000_000` before writing it into the `cost` block. yuseferi fixed the same
bug upstream in `907b496` (see [source-map.md](source-map.md)).

¹ yuseferi writes `Provider.Model` (the V2 runtime type) — not `ModelConfig`. The fields listed above are the `Provider.Model` equivalents. yuseferi's `capabilities` sub-object is in the **runtime** shape, not the config-file shape, and OpenCode accepts it because the plugin returns it via the `provider.models` hook directly into the runtime model registry.

² yuseferi uses `capabilities.input` / `capabilities.output` (the V2 runtime struct) instead of the `modalities` config key. Both express the same intent but through different code paths.

### 2b. `Provider.Model` / V2 runtime capabilities (yuseferi only)

`build-model.ts` populates the runtime `capabilities` struct directly:

| Capability field | Source | Value |
|---|---|---|
| `capabilities.temperature` | hardcoded | `true` |
| `capabilities.reasoning` | hardcoded | `false` — **always disabled** regardless of model |
| `capabilities.attachment` | `supports_vision \|\| type === 'audio'` | boolean |
| `capabilities.toolcall` | `supports_function_calling` | boolean |
| `capabilities.input.text` | hardcoded | `true` |
| `capabilities.input.audio` | `type === 'audio'` (name heuristic) | boolean |
| `capabilities.input.image` | `supports_vision` | boolean |
| `capabilities.input.video` | hardcoded | `false` |
| `capabilities.input.pdf` | hardcoded | `false` — always, no LiteLLM source used |
| `capabilities.output.text` | `type !== 'image'` | boolean |
| `capabilities.output.audio` | hardcoded | `false` |
| `capabilities.output.image` | `type === 'image'` | boolean |
| `capabilities.output.video` | hardcoded | `false` |
| `capabilities.output.pdf` | hardcoded | `false` |
| `capabilities.interleaved` | hardcoded | `false` — **schema-invalid for `ModelConfig`**; valid for V2 runtime type |
| `cost.input` / `cost.output` | hardcoded | `0` |
| `cost.cache.read` / `cost.cache.write` | hardcoded | `0` |
| `limit.context` | `max_input_tokens ?? 0` from `/v1/models` | number |
| `limit.input` | `max_input_tokens` | number \| undefined |
| `limit.output` | `max_output_tokens ?? 0` from `/v1/models` | number |
| `status` | hardcoded | `"active"` |

---

## 3. LiteLLM API endpoints used

| Endpoint | Auth | Response shape | BlakeHastings | yuseferi | playground-gen |
|---|---|---|---|---|---|
| `GET /v1/models` | optional Bearer | `{"data": [{"id": "…", …}]}` | ✓ primary source | ✓ primary source | — |
| `GET /public/model_hub` | none | plain JSON array of `ModelGroupInfoProxy` | — | — | ✓ primary source |
| `GET /v1/model/info` | Bearer required | `{"data": [{"key":"…","model_info":{…}}]}` | — | — | ✓ optional (`--bearer`) |
| `GET /public/model_hub/info` | none | hub metadata | — | — | — |

### Fields from `GET /v1/models` — used by BlakeHastings and yuseferi

| LiteLLM field | BlakeHastings maps to | yuseferi maps to |
|---|---|---|
| `data[].id` | `models.<id>.id` + `models.<id>.name` | `Model.id` + `Model.name` (via `formatModelName`) |
| `data[].mode` | — | `categorizeModel()` → `capabilities.*` modality |
| `data[].max_input_tokens` | — | `limit.context` + `limit.input` |
| `data[].max_output_tokens` | — | `limit.output` |
| `data[].supports_function_calling` | — | `capabilities.toolcall` |
| `data[].supports_vision` | — | `capabilities.attachment` + `capabilities.input.image` |
| `data[].litellm_provider` | — | `extractModelOwner()` (display only) |

### Fields from `GET /public/model_hub` — used by playground-gen

| LiteLLM field | playground-gen maps to |
|---|---|
| `model_group` | model key + `id` + `name` |
| `mode` | category detection → blacklist membership |
| `max_input_tokens` | `limit.context` + `limit.input` |
| `max_output_tokens` | `limit.output` |
| `input_cost_per_token` | `cost.input` |
| `output_cost_per_token` | `cost.output` |
| `cache_read_input_token_cost` | `cost.cache_read` (fallback if model/info absent) |
| `cache_creation_input_token_cost` | `cost.cache_write` (fallback if model/info absent) |
| `input_cost_per_token_above_200k_tokens` | `cost.context_over_200k.input` |
| `output_cost_per_token_above_200k_tokens` | `cost.context_over_200k.output` |
| `supports_function_calling` | `tool_call` |
| `supports_parallel_function_calling` | `tool_call` (OR'd with above) |
| `supports_vision` | `attachment` + `modalities.input: ["image"]` |
| `supports_reasoning` | `reasoning` |
| `supports_web_search` | — |
| `supports_url_context` | — |
| `health_status` | — |
| `tpm` / `rpm` | — |
| `providers` | — |

### Fields from `GET /v1/model/info` — used by playground-gen only (requires `--bearer`)

Each item in `data[]` has a nested `model_info` sub-object. All fields below live **inside `model_info`**, not at the top level of the array item.

| LiteLLM field (inside `model_info`) | playground-gen maps to |
|---|---|
| `max_input_tokens` | `limit.context` + `limit.input` (preferred over hub) |
| `max_output_tokens` | `limit.output` (preferred over hub) |
| `max_tokens` | `limit.output` (fallback alias) |
| `input_cost_per_token` | `cost.input` (preferred over hub) |
| `output_cost_per_token` | `cost.output` (preferred over hub) |
| `cache_read_input_token_cost` | `cost.cache_read` |
| `cache_creation_input_token_cost` | `cost.cache_write` |
| `input_cost_per_token_above_200k_tokens` | `cost.context_over_200k.input` (preferred over hub) |
| `output_cost_per_token_above_200k_tokens` | `cost.context_over_200k.output` (preferred over hub) |
| `cache_read_input_token_cost_above_200k_tokens`, `cache_creation_input_token_cost_above_200k_tokens` | `cost.context_over_200k.cache_read` / `cache_write` (else the base cache price) |
| `*_above_128k_tokens`, `*_above_272k_tokens`, `*_above_100k_tokens` | — (no v1 field; the TypeScript plugin maps them as V2 cost tiers) |
| `supports_vision` | `attachment` + `modalities.input: ["image"]` (confirms hub value) |
| `supports_function_calling` | `tool_call` (confirms hub value) |
| `supports_reasoning` | `reasoning` (confirms hub value) |
| `supports_audio_input` | `modalities.input: ["audio"]` — **only available from this endpoint** |
| `supports_audio_output` | `modalities.output: ["audio"]` — **only available from this endpoint** |
| `supports_pdf_input` | `modalities.input: ["pdf"]` — **only available from this endpoint** |
| `supports_prompt_caching` | — |
| `supports_system_messages` | — |
| `litellm_provider` | — |
| `mode` | — |

---

## 4. Non-chat model handling

Non-chat models (embedding, TTS, image generation, etc.) clutter the model picker
and are not useful for code-assistance chat. Each implementation handles them
differently:

| Behaviour | BlakeHastings | yuseferi | playground-gen |
|---|---|---|---|
| Detects non-chat models | no | yes — `categorizeModel()` on `mode` + id heuristics | yes — `_mode_to_category()` on `mode` field, name heuristics as fallback |
| Strategy for non-chat models | no filtering — all models active | no filtering — all models active (embedding/image/audio included) | provider-level `blacklist` array |
| All model data preserved | yes | yes | yes — all models in `models` block with full metadata |
| Granularity of opt-in | n/a | n/a | per-category CLI flags: `--enable-embedding`, `--enable-audio-speech`, `--enable-transcription`, `--enable-image-generation`, `--enable-video-generation`, `--enable-ocr`, `--enable-ranking`, `--enable-all` |

### How the playground-gen blacklist works

> **V2 caveat:** OpenCode v2 normalizes the legacy `provider` config shape but omits the
> legacy provider keys `id`, `whitelist` and `blacklist` and the model keys `release_date`,
> `attachment`, `reasoning`, `temperature` with an "omitted unsupported legacy setting"
> diagnostic (`packages/core/src/config/normalize.ts`, `unsupportedProvider` / `unsupportedModel`).
> The description below (and the `blacklist`-based hiding in the generated file) therefore
> reflects v1 behavior; its effect on v2 has not been re-verified here.

All models — chat and non-chat — are written as active entries in the `"models"`
block with full cost, limit, and capability metadata. Non-chat models whose
category is not opted-in are additionally listed in the provider-level
`"blacklist"` array, which causes OpenCode to hide them from the model picker
(`provider.ts` L1373–1377) while leaving their data intact for reference.

Each category group in the blacklist is preceded by a JSONC comment explaining
why those models are hidden:

```jsonc
"blacklist": [
  // embedding model — not used by opencode
  "text-embedding-ada-002",
  "text-embedding-3-large",
  // image generation model — not used by opencode
  "dall-e-3"
],
```

To enable a category, pass `--enable-<category>` when generating the config —
those model IDs are then omitted from the blacklist. `--enable-all` suppresses
the `blacklist` key entirely. The user can also manually remove IDs from the
blacklist in the generated file without regenerating it.

---

## 5. Auth and provider-setup flow

| Aspect | BlakeHastings | yuseferi | playground-gen |
|---|---|---|---|
| Auth mechanism | Full `/connect litellm` UI: `auth` hook with `loader` + `authorize` method. Stores API key + `baseURL` in `~/.local/share/opencode/auth.json`. | Reads `options.apiKey` from provider config or `LITELLM_API_KEY` / `LITELLM_MASTER_KEY` env. No `/connect` flow. | `--bearer TOKEN` arg for `/v1/model/info`. API key not written to config. |
| Provider discovery | Reads `auth.json`, falls back to `opencode.json`. Default: `http://localhost:4000`. | Reads `options.baseURL` from provider config, then auto-detects `localhost:4000`, `:8000`, `:8080`. | `--base-url` required argument. |
| Config written at runtime | `config` hook writes `provider.litellm` into `opencode.json` on every startup. | `provider.models` hook returns model map; user must declare provider shell in `opencode.json`. | Static `opencode.jsonc` file; must re-run script to update. |
| Multiple providers | Single `litellm` provider. | `litellm` + optional `litellm-responses` for OpenAI reasoning-tier routing. | Single provider; key and name configurable. |
| Session ID tagging | Yes — `chat.params` hook injects `litellm_session_id` into `providerOptions.litellm`. | No (noted as roadmap item). | n/a |

---

## 6. Runtime effects of model fields

Exact locations in the OpenCode source where each field is read and what effect it has.

| Field | File + line | Effect |
|---|---|---|
| `capabilities.temperature` | `llm.ts` L171–173 | If `false`, temperature is never sent; agent/model temperature settings are ignored |
| `capabilities.reasoning` | `transform.ts` `variants()` L630; `options()` L1102 | If `false`, no reasoning-effort variants are generated; no `thinkingConfig` injected for Google |
| `capabilities.attachment` | `transform.ts` `unsupportedParts()` L418 | If `false`, image/file parts in user messages are replaced with an error-text message |
| `capabilities.input.*` | `transform.ts` `unsupportedParts()` L418 | Per-modality gate: `image`, `audio`, `video`, `pdf` checked individually against attached file MIME type |
| `capabilities.interleaved` | `transform.ts` `normalizeMessages()` L306–337 | If `{ field: "reasoning_content" \| "reasoning_details" }`, reasoning text is extracted from assistant messages and injected as a provider option under that field name |
| `capabilities.toolcall` | (not gated in source — tools are always offered) | Informs OpenCode UI; not used as a request gate |
| `limit.output` | `transform.ts` `maxOutputTokens()` L1281 | `min(limit.output, 32 000)` caps `maxOutputTokens` on every request |
| `limit.output` | `transform.ts` `variants()` L858–866 | Anthropic `thinking.budgetTokens` = `min(31 999, limit.output − 1)` |
| `limit.output` | `transform.ts` `options()` L1120 | Kimi-k2 on Anthropic SDK: `thinking.budgetTokens` = `min(16 000, floor(limit.output / 2 − 1))` |
| `release_date` | `transform.ts` `openaiReasoningEfforts()` L583–584 | Date-gates whether `none` and `xhigh` reasoning effort tiers are offered for OpenAI models |
| `api.npm` | `transform.ts` throughout | Selects provider-specific message transforms, caching strategy, providerOptions key name |
| `api.id` | `transform.ts` throughout | Selects model-specific transforms (Claude tool-call ID scrubbing, Deepseek reasoning injection, etc.) |
| `options` (per-model) | `llm.ts` L141 | Merged into request options; can override provider-level options per model |
| `headers` (per-model) | `llm.ts` L387 | Merged into HTTP headers on every request to this model |
| `variants` (per-model) | `llm.ts` L130–133 | Selected by user's variant choice at session start; merged into request options |
| `modalities.input` | `transform.ts` `unsupportedParts()` L418 | Same gate as `capabilities.input.*` — only one of the two schemas is present depending on whether the model came from config or models.dev |

---

## 7. Coverage summary

### Provider fields

| Field | Any source sets it? | Gap |
|---|---|---|
| `npm` | all four | — |
| `name` | BlakeHastings, playground-gen, oclitellmac-server | yuseferi requires user to set it |
| `options.baseURL` | all four | — |
| `options.apiKey` | BlakeHastings (runtime injection), yuseferi (runtime read), oclitellmac-server (direct injection) | playground-gen intentionally omits — user provides |
| `options.litellmProxy` | none | removed from opencode upstream; no implementation needs it anymore (see §1a) |
| `options.timeout` / `chunkTimeout` / `headerTimeout` / `setCacheKey` | playground-gen, oclitellmac-server | BlakeHastings, yuseferi |
| `env` | none | all four (not needed: keys are injected or set by the user) |
| `whitelist` | none | all four implementations |
| `blacklist` | playground-gen, oclitellmac-server (non-chat filtering) | BlakeHastings, yuseferi |

### Model fields

| Field | BlakeHastings | yuseferi | playground-gen | oclitellmac-server | Remaining gap |
|---|---|---|---|---|---|
| `id` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `name` | ✓ | ✓ | ✓ | ✓ | — |
| `tool_call` / `toolcall` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `attachment` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `reasoning` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `temperature` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `interleaved` | — | — | — | — | all four — no reliable LiteLLM source |
| `cost.input` / `cost.output` | — | ✓ (fixed in `907b496`) | ✓ (per-million conversion applied) | ✓ (per-million conversion applied) | BlakeHastings |
| `cost.cache_read` / `cost.cache_write` | — | ✓ | ✓ (with `--bearer`) | ✓ | BlakeHastings |
| `cost.context_over_200k` | — | — | ✓ (with `--bearer`) | ✓ | BlakeHastings, yuseferi |
| `limit.context` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `limit.output` | — | ✓ | ✓ | ✓ | BlakeHastings |
| `modalities.input` / `output` | — | ✓ (via V2 capabilities) | ✓ | ✓ | BlakeHastings |
| `release_date` | — | ✗ empty string | — | — | all four (affects reasoning variant date gating; no reliable LiteLLM source) |
| `status` | — | ✓ (`"active"`) | ✓ (`"active"`) | ✓ (`"active"`) | BlakeHastings |
| `family` | — | — | — | — | all four — no reliable LiteLLM source |
| `variants` | — | ✓ (`34db713`) | ✓ (reasoning-effort levels) | ✓ (reasoning-effort levels) | BlakeHastings |
| `headers` | — | ✗ empty object | — | — | all four |

---

## 8. oclitellmac-server Plugin

**Location**: `plugins/oclitellmac/server/`

**Approach**: Multi-endpoint auto-configuration. Reads `~/.config/oclitellmac/server.json`, fetches models from multiple LiteLLM proxies and registers each endpoint as a provider through the V2 plugin API at setup time. For the mechanism (setup flow, registered definitions, routes, budget tracking, caching), when working on the plugin, [read here](../../plugins/oclitellmac/server/ARCHITECTURE.md).

### Differences from Other Implementations

| Aspect | oclitellmac-server |
|---|---|
| **Plugin API** | V2 (`ctx.provider.transform`), unlike BlakeHastings (v1 `config` hook) |
| **Configuration** | External `server.json` (not `opencode.json`) |
| **Providers** | Multiple providers per plugin (vs. one) |
| **Auth storage** | Direct injection via provider settings (not auth.json) |
| **Model discovery** | Same endpoints as playground-gen (`/public/model_hub` + `/v1/model/info`) |
| **Caching** | File-based with fallback (playground-gen has none) |
| **Budget tracking** | Continuous polling + refresh on each prompt (unique feature) |
| **Restart required** | Yes (for config changes) |

### Companion: oclitellmac-tui

**Location**: `plugins/oclitellmac/tui/`

**Purpose**: TUI plugin that displays budget data in OpenCode sidebar by reading files from `~/.local/state/oclitellmac/key-info/`.

**Features**:
- File watcher (`fs.watch()` + polling fallback) for instant updates
- Color-coded budget alerts (green/yellow/red)
- Multiple provider display in sidebar
- Zero network calls (pure file-based)

---

## 9. Feature comparison with yuseferi

Checked against yuseferi `v1.13.1` and the LiteLLM source (both pinned in [source-map.md](source-map.md)). BlakeHastings has not changed since its pin. Each yuseferi feature was checked against LiteLLM before porting; several are implemented differently in `oclitellmac` because LiteLLM offers a better source.

### yuseferi features and what `oclitellmac` does

| Feature | yuseferi | `oclitellmac` | Decision and evidence |
|---|---|---|---|
| Responses API routing | `mode: "responses"` → `@opencode/ai/providers/openai/responses` | `mode: "responses"` → `@opencode/ai/providers/openai-compatible/responses` | **Adapted.** LiteLLM bridges Chat Completions to Responses for these models (`litellm/main.py`, `responses/bridge_check.py`), but the bridge loses reasoning between turns. The compatible package runs stateless with encrypted reasoning and avoids the OpenAI package's gpt-5-only defaults. The Anthropic route still wins. |
| `temperature` capability | `true` when `supported_openai_params` lists it, otherwise unset | `true` or `false` from the same list, unset when unknown | **Adapted.** OpenCode drops a configured temperature only for `false` (`packages/ai/src/route/client.ts`); LiteLLM's list reflects sampling support per provider (for example Anthropic and Bedrock `sampling_params`). An explicit `false` stops rejected requests for o-series models. |
| Reasoning-effort levels | Own inference from sparse flags plus a hard-coded GPT-5 Pro table | `supported_reasoning_efforts` from `/public/model_hub` | **Replaced.** LiteLLM resolves the levels itself per deployment and intersects them across the group (`ModelGroupInfo.supported_reasoning_efforts`, `litellm_core_utils/reasoning_effort_capability.py`). For gateways without the field, `oclitellmac` falls back to the flags with LiteLLM's polarity rules. No model table to maintain. |
| Automatic `cacheFormat` | `anthropic` when `supported_openai_params` lists `cache_control` | Same, on the OpenAI-compatible route only, in addition to `cacheBreakpointModels` | **Adopted.** LiteLLM lists `cache_control` for Anthropic and Azure AI (`llms/anthropic/chat/transformation.py`, `llms/azure_ai/chat/transformation.py`), which accept the markers. Since OpenCode v2.6 also for upstream Claude models, see §10. |
| Display names | `display_name`, formatted IDs, `modelNameTemplate` | `display_name` when set, otherwise the raw ID | **Partly adopted.** `display_name` is not a LiteLLM catalog field; it exists only when the gateway operator sets it, so it is a deliberate label. ID formatting and templates are rejected: OpenCode groups models by provider, and the raw ID is what users type. |
| Include/exclude globs | `includeModels` / `excludeModels` | Same names and semantics (exclude wins) | **Adopted.** Needed to split one gateway between several endpoints. |
| Capability overrides | `modelCapabilities` with LiteLLM flag names, exact IDs | `modelCapabilities` with OpenCode capability fields (`tools`, `temperature`, `input`, `output`), glob keys | **Adapted.** Overrides act on what OpenCode reads, so a fix cannot be lost in mapping. |
| `modelCompatibility` | Per-model `cacheFormat` override | Not added | **Rejected.** `cacheBreakpointModels` and `anthropicModels` already cover it. |
| Custom request headers | Provider `headers` | `providerOptions.headers`, also sent with discovery and budget requests | **Adopted.** |
| Separate management host and endpoints | `managementBaseURL`, `modelsEndpoint`, `modelInfoEndpoint` | Not added | **Deferred.** No known use for `oclitellmac` users; the gateway serves both. |
| Stale-while-revalidate cache | Starts from the cache, refreshes in the background | Not added | **Deferred.** OpenCode does not wait for plugins (v2.4+), so a live fetch does not block startup; the models appear when discovery finishes. A cache-first start would only make them appear sooner, at the cost of serving stale metadata. |
| Authentication | Connect dialog, stored credentials, SSO and OIDC | Not added | **Rejected for now.** A design change away from `server.json` keys. |

### OpenCode v2.5 features added

| Feature | `oclitellmac` option |
|---|---|
| Mutual TLS (`Provider.Settings.tls`) | `providerOptions.tls`; the plugin resolves `{file:}`/`{env:}` in `server.json` itself, since OpenCode substitutes them only in its own config files. Also used for the plugin's own requests. |
| Prompt-cache warming (`Provider.Settings.cache.warming`) | `providerOptions.cacheWarming` |

Not used: `compatibility.requireSignature` (LiteLLM returns signed thinking blocks for Claude), `supportsSystemUpdates` and `capabilities.freeform` (no LiteLLM source), and the `video` model type (no OpenAI-compatible video package exists). The `embedding` and `transcription` types are used since OpenCode v2.6, see §10.

### Features `oclitellmac` has and yuseferi lacks

- Several LiteLLM endpoints from one config file, each registered as its own provider.
- Budget tracking with a TUI sidebar.
- Anthropic-native route for Claude models by default (`anthropicModels`), with thinking variants.
- Image-generation models wired to the `image_generate` tool.
- Provider options `timeout`, `chunkTimeout`, `headerTimeout`, `encoding`, `setCacheKey`, `cacheTTL`.
- Extended-context cost tiers, one per LiteLLM price threshold (100k, 128k, 200k, 272k).
- Prompt-cache prefix diagnostics.

### Other LiteLLM plugins on GitHub (not tracked)

A GitHub search on 2026-12-17 found further OpenCode LiteLLM plugins that are not submodules. Small single-purpose plugins with ideas not covered above: session affinity headers (`StannisMod/opencode-litellm-affinity`, `cleardevice/opencode-litellm-session`), showing the model and fallback LiteLLM actually used (`MatteyGG/opencode-litellm-route`), per-repository headers (`aproorg/opencode-litellm-headers`) and MCP server discovery (`kenny000666/opencode-litellm-mcp-autodiscovery`). Larger V2 auto-config plugins: `gianni-bischoff/opencode-litellm-plugin`, `rpchen/opencode-litellm-provider`, `dan-jeff/opencode-litellm-provider`.

## 10. OpenCode v2.6 and its built-in LiteLLM provider

Checked against OpenCode `v2.6.0` (`packages/core/src/plugin/provider/litellm.ts`, `discovery.ts`, `gateway.ts`) and the LiteLLM source, both pinned in [source-map.md](source-map.md). OpenCode now ships a `litellm` provider, on by default, that appears once it finds a LiteLLM URL in its config, `LITELLM_BASE_URL`/`LITELLM_PROXY_URL` or `/connect`.

| Feature | Built-in `litellm` provider | `oclitellmac` | Decision and evidence |
|---|---|---|---|
| Several deployments under one model name | Capabilities all deployments report, smallest limits, first deployment's cost | Same flags and limits; common `supported_openai_params` and effort lists; highest cost | **Adopted, cost adapted.** LiteLLM may route a request to any deployment. Its model hub merges the other way (`router-core/src/group_info.rs`: any flag, largest limit, last deployment's params), so the merged `/v1/model/info` values now win over the hub. The highest cost matches the hub and never understates spending. |
| Family and release date | models.dev entry found via `catalogModel` | Same lookup, from the upstream model (`litellm_params.model`) and then the model name | **Adopted.** OpenCode keys behavior on `family`: the Claude context cap (`claude-context-caps.ts`), longer header timeouts for Gemini and DeepSeek (`provider.ts`), family prompts (`optimize.ts`). Without a family none of it reached plugin models. |
| Anthropic breakpoints by upstream name | `cacheFormat: "anthropic"` when the upstream model contains `claude` | Same, in addition to `supported_openai_params` and `cacheBreakpointModels` | **Adopted.** Bedrock and Vertex Claude take `cache_control` without listing it (`llms/bedrock/chat/converse_transformation.py`, `llms/vertex_ai/vertex_ai_partner_models/anthropic/`). |
| Reasoning variants | `Variant.resolve` from OpenCode's tables when `supports_reasoning` | `supported_reasoning_efforts` as LiteLLM resolves them | **Kept.** LiteLLM's levels are per deployment and intersected; OpenCode's tables only know catalog model IDs. |
| Routes | Chat Completions for every model | Anthropic Messages for Claude, Responses for `mode: "responses"` | **Kept.** See §9. |
| Non-chat models | Dropped | Opt-in categories; image, speech, transcription and embedding models get their own types | **Extended.** `Model.Type` gains `speech`; speech and transcription models serve the experimental generate API (`generate.ts`, `model-resolver.ts`). |
| Plain `/v1/models` fallback | Used when the key may not read `/v1/model/info` | Not added | **Deferred.** The plugin then falls back to its model cache; a key without model-info access is not a known `oclitellmac` setup. |
| Authentication | API key, env variables, browser sign-in (LiteLLM v1.99.0+), company identities | Key in `server.json` (`{file:}`/`{env:}`) | **Not adopted.** The built-in provider is the choice for sign-in; the plugin keeps several endpoints and the budget sidebar. |

For the user-facing comparison and when to use which, [read here](../../plugins/oclitellmac/docs/BUILTIN-LITELLM-COMPARISON.md).

The provider ID `litellm` belongs to the built-in provider. An `oclitellmac` endpoint with that `providerKey` would be taken over when the built-in provider finds a URL, so the plugin docs advise against it.

---

*Files inspected per repo are listed in [source-map.md](source-map.md), which is the single source of truth for the commit/tag/date of every third-party repo compared in this document.*
