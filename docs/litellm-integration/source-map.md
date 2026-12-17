# LiteLLM Integration — Third-Party Source Map

Single source of truth for the exact commit of every third-party repository
referenced by the LiteLLM integration docs (`field-coverage-comparison.md`,
`implementation-guide.md`, `shared-pipeline-architecture.md`) and by the
`oclitellmac` plugin / `config-generator` tool implementations.

Do not copy these commit SHAs, tags, or dates into any other file. Link to
this file instead — see the
[markdown style guide](../../.agents/docs/markdown-style-guide.md) for the
single-source-of-truth convention.

## Reference commits

| Repo (submodule path) | Commit | Tag / Version | Date |
|---|---|---|---|
| `repos/opencode` | [`a1053508`](https://github.com/anomalyco/opencode/commit/a105350812f05f914c768e468559dbd6bd508d8e) | `v1.18.13` | 2026-08-04 |
| `repos/opencode-litellm@BlakeHastings` | [`311b9c36`](https://github.com/BlakeHastings/opencode-litellm/commit/311b9c36c793c268bfbf8f2700822ce5632e688b) | `master` (PR #2 merge) | 2026-04-23 |
| `~/workspace/oss/litellm` (clone, not a submodule) | [`533ae6b0`](https://github.com/BerriAI/litellm/commit/533ae6b095701d91d17b96f4724728146e4f5756) | `main` | 2026-12-17 |
| `repos/opencode-litellm@yuseferi` | [`ee5f3161`](https://github.com/yuseferi/opencode-litellm/commit/ee5f3161222928a2c566eb458fc2ddc9d67c12af) | `v1.13.1` | 2026-12-16 |

`oclitellmac` (`plugins/oclitellmac/`) v0.6.0 and later target the **opencode v2**
plugin API (see the v2 port section below); v0.5.x targeted opencode ≥ v1.18.13. Behavior documented for older opencode releases
(e.g. the removed `litellmProxy` option, see below) does not apply.

## Files inspected per repo

Use these paths as the starting point when re-diffing after a future
submodule bump.

### `repos/opencode` (`a1053508`, `v1.18.13`)

- `packages/core/src/v1/config/provider.ts` — `ModelConfig` / `ProviderConfig` schema (the shape written into `opencode.json` / injected by the `config` hook). Relocated here from the pre-rewrite `packages/opencode/src/config/provider.ts`; same field shape.
- `packages/core/src/config/provider.ts` — newer Effect-based v2 provider schema (not yet the config-file format; used internally / by the v2 plugin API).
- `packages/opencode/src/provider/provider.ts` — provider/model database merge logic, header/chunk timeout handling.
- `packages/opencode/src/provider/transform.ts` — request transforms gated by model config fields (`reasoning`, `interleaved`, `limit.output`, etc.).
- `packages/opencode/src/session/llm.ts` — request preparation, tool injection.
- `packages/opencode/src/session/session.ts` — cost calculation (`cost.input`/`output` treated as USD per **million** tokens, divided by `1_000_000`).
- `packages/opencode/src/plugin/index.ts` — classic (v1) plugin hook dispatch, including the `config` hook still used by `oclitellmac`.
- `packages/plugin/src/index.ts` — classic plugin `Hooks` type definitions.
- `packages/plugin/src/v2/effect/` and `packages/plugin/src/v2/promise/` — earlier layout of the Effect-based plugin API. The `oclitellmac` v2 port targets the layout listed in the v2 port section below.

### `repos/opencode-litellm@BlakeHastings` (`311b9c36`)

- `src/index.ts` — single-provider plugin using `config` + `auth` + `chat.params` hooks.

### `repos/opencode-litellm@yuseferi` (`ee5f3161`, `v1.13.1`)

- `src/plugin/v2.ts` — OpenCode 2 entrypoint: provider discovery, `Model.Info` construction (`toProviderModels`), Responses-API package override, Anthropic variants, cache hydration.
- `src/plugin/index.ts` — shared discovery and OpenCode 1 entrypoint: `/v1/models` + `/v1/model/info` enrichment, `temperature` and cache hints from `supported_openai_params`, `display_name`.
- `src/plugin/integration.ts`, `src/plugin/auth.ts`, `src/utils/sso.ts` — connect-dialog integration and LiteLLM SSO / OIDC sign-in.
- `src/utils/litellm-api.ts` — LiteLLM API client, management host and endpoint overrides, health probe.
- `src/utils/reasoning-efforts.ts` — reasoning-effort inference from sparse LiteLLM flags.
- `src/utils/model-filter.ts`, `model-capabilities.ts`, `model-compatibility.ts`, `format-model-name.ts`, `model-cache.ts`, `transport.ts` — per-option helpers (`includeModels`/`excludeModels`, `modelCapabilities`, `modelCompatibility`, `modelNameTemplate`, stale-while-revalidate cache, `mode: "responses"` detection).

For the features this release has and `oclitellmac` lacks, [read here](field-coverage-comparison.md#9-feature-comparison-with-yuseferi).

### `~/workspace/oss/litellm` (`533ae6b0`)

Not a submodule: a local clone used to verify what LiteLLM reports. When re-checking, `git pull` it and update the row above.

- `litellm/types/router.py` — `ModelGroupInfo`, the `/public/model_hub` entry shape (`supported_reasoning_efforts`, `supported_openai_params`, `mode`).
- `litellm/litellm_core_utils/reasoning_effort_capability.py` — `resolve_supported_reasoning_efforts`, the per-deployment effort rules mirrored by the plugin's fallback.
- `litellm/router_rust/surface/model_info.py` and `litellm/rust/crates/router-core/src/group_info.rs` — model-hub group merge: effort levels intersected, `supports_*` flags set when any deployment has them, the largest token limits, the highest costs, and the last deployment's `supported_openai_params`.
- `litellm/llms/bedrock/chat/converse_transformation.py`, `litellm/llms/vertex_ai/vertex_ai_partner_models/anthropic/` — Bedrock and Vertex Claude forward `cache_control` without listing it as a supported parameter.
- `litellm/utils.py` (`_build_model_info`) and `litellm/types/utils.py` (`ModelInfoBase`) — `/v1/model/info` fields, including `supported_openai_params`.
- `litellm/llms/anthropic/chat/transformation.py`, `litellm/llms/azure_ai/chat/transformation.py` — providers that list `cache_control` as a supported parameter.
- `litellm/main.py`, `litellm/responses/bridge_check.py` — Chat Completions bridge for `mode: "responses"` models.
- `model_prices_and_context_window.json` — which catalog models have `mode: "responses"`.

## `oclitellmac` v2 port (`repos/opencode`)

The v2 server and TUI plugins are verified against `repos/opencode` at
[`9399e28e`](https://github.com/anomalyco/opencode/commit/9399e28ed575268f8fedd04d790b7c32c0352b54)
(`v2.6.0`, 2026-12-17). They were previously verified against
[`d98c6c18`](https://github.com/anomalyco/opencode/commit/d98c6c183c72d0f9aa66108721b2a27c04936df2)
(`v2.5.1`, 2026-12-09),
[`9bbb8ce1`](https://github.com/anomalyco/opencode/commit/9bbb8ce18c80f099e0e448775f59d965ead40a21)
(`v2.2.5`, 2026-10-30),
[`68bc26b7`](https://github.com/anomalyco/opencode/commit/68bc26b7da1990ce10ffecfbc1e09eb13aa5d824)
(`v2.1.4`, 2026-10-23) and first ported against
[`e7a34f09`](https://github.com/anomalyco/opencode/commit/e7a34f09bfd9134dfade5a8ddb843f7030bc9a69)
(`v2.0.24`, 2026-10-06). The v1 table above still pins what the field-mapping
docs and `config-generator` were verified against.

Files inspected (all re-checked at `v2.6.0`):

- `packages/core/src/plugin/module.ts` — server plugin module shape (`{ id, setup }`).
- `packages/plugin/src/promise/` — Promise plugin API (`ctx.provider.transform`, `ctx.session.hook`).
- `packages/tui/src/plugin/context.tsx` and `packages/plugin/src/tui/` — TUI plugin shape and context (`ctx.ui.slot`, `ctx.theme`).
- `packages/schema/src/provider.ts`, `packages/schema/src/model.ts` and `packages/schema/src/model-compatibility.ts` — `Provider.Info` / `Model.Info`, compatibility fields (`cacheFormat`, `supportsPromptCacheKey`).
- `packages/core/src/model.ts` and `packages/core/src/model-resolver.ts` — package resolution (`model.package ?? provider.package`), settings merge (provider compatibility, then model compatibility), timeouts, request encoding.
- `packages/core/src/provider.ts` — bundled provider packages (`builtins`), timeout defaults.
- `packages/ai/src/providers/openai-compatible.ts` (since `v2.4` one provider with `language`, `image`, `embedding`, `speech`, `transcription` and `decision` APIs), `openai-compatible/images.ts`, `anthropic.ts` and `anthropic-compatible.ts` — native provider packages and their settings, including the image entrypoint.
- `packages/core/src/tool/plugin/image-generate.ts` — built-in `image_generate` tool backed by image models.
- `packages/ai/src/protocols/utils/cache.ts` — mapping of `cache.ttl` to OpenAI request fields.
- `packages/ai/src/cache-policy.ts` and `packages/ai/src/protocols/openai-chat.ts` — prompt-cache breakpoints: Anthropic-style routes by default, any route whose model declares `compatibility.cacheFormat`.
- `packages/plugin/src/runtime.ts` — plugin runtime guard (plugins must use the host's `effect` and `@opencode/plugin`).
- `packages/ai/src/protocols/anthropic-messages.ts` and `packages/core/src/variant.ts` — Anthropic request shape, thinking and effort variants.
- `packages/cli/src/config/` — `cli.json` (replaces `tui.json`) and service config.
- `packages/plugin/src/host.ts` — local plugin directory resolution (`exports` or conventional root files).
- `packages/core/src/plugin/provider/litellm.ts`, `discovery.ts` and `gateway.ts` — OpenCode's built-in LiteLLM provider, gateway model discovery and the models.dev lookup (`catalogModel`) the plugin mirrors.
- `packages/core/src/plugin/provider/claude-context-caps.ts`, `packages/core/src/provider.ts` (`timeouts`) and `packages/core/src/plugin/optimize.ts` — behavior keyed on `Model.Info.family`.
- `packages/core/src/models-dev.ts` and `packages/core/src/model-resolver.ts` (`loadMedia`) — entrypoints for speech and transcription models.

### Changes from `v2.5.1` to `v2.6.0` relevant to `oclitellmac`

The plugin API, module shape, session hooks, TUI slot and the provider packages the plugin names stay compatible. Removed: `@opencode/ai/providers/openai-compatible-responses` (the plugin uses `openai-compatible/responses`, which remains). The type check and tests pass against `@opencode/plugin` 2.6.0; OpenCode 2.6.0 ships OpenTUI 0.9.18, to which `oclitellmac` pins its dev dependencies.

- LiteLLM is a built-in provider (`litellm`), on by default, with API-key or browser sign-in (LiteLLM v1.99.0+) and discovery from `/v1/model/info`. It registers only chat models through Chat Completions, keeps capabilities all deployments report and the smallest limits, takes family and release date from models.dev, derives effort levels from OpenCode's tables and adds Anthropic breakpoints to models whose upstream name contains `claude`. `oclitellmac` adopts the deployment merge and the models.dev lookup; the plugin documents why its `providerKey` should not be `litellm`.
- `providers.<id>.discovery` (`openai`, `openrouter`, `litellm`) lists a custom provider's models from its gateway. Not used: the plugin registers its providers itself.
- `Model.Type` adds `speech`. Speech and transcription models serve the experimental generate API (`POST /api/experimental/generate/speech|transcription`, plugin `ctx.experimental.generate.transcription`). `oclitellmac` registers enabled `audio_speech`, `transcription` and `embedding` models with these types.
- Claude models (`family` starting with `claude`) with a context window above 432k are capped at 432,000 tokens on every provider; `"-opencode.provider.claude-context-caps"` in `plugins` turns it off. The cap only reaches plugin models with a family, which `oclitellmac` now sets from models.dev.
- `Model.Info.realtime` and `experimental.defaultVariant`, the `experimental.step` session hook, GUI plugins on Psychoscript (`@opencode/plugin/gui-experimental/*`). Not used by `oclitellmac`.
- OpenCode sends its `User-Agent` on all AI HTTP requests, retries no permanent TLS certificate errors, and streams raw Open Responses reasoning deltas.

### Changes from `v2.2.5` to `v2.5.1` relevant to `oclitellmac`

No change was needed for the plugin to work: the plugin API, the module shape, `ctx.provider.transform`, the session hooks it uses, the TUI `sidebar.content` slot and the provider packages it names are compatible. The type check and tests pass against `@opencode/plugin` 2.5.1.

- `@opencode/plugin` 2.5.x accepts `@opentui/*` >= 0.8.0 as peers (2.3 briefly required 0.9.4); OpenCode 2.5.1 ships OpenTUI 0.9.13. `oclitellmac` pins its dev dependencies to 0.9.13.
- Provider packages were rewritten on a common `Provider.make` base. `@opencode/ai/providers/openai-compatible` now also serves embedding, speech, transcription and decision models; `openai-compatible/images`, `openai-compatible/responses` and `anthropic` keep their entrypoints and settings.
- `Model.Info.type` adds `video`, `realtime`, `embedding` and `transcription`. Only image and video models are used by built-in tools (`image_generate`, `video_generate`); no OpenAI-compatible video entrypoint exists, and nothing in core consumes embedding or transcription models yet. `oclitellmac` keeps registering those categories as disabled chat models.
- `Provider.Settings.tls` (`cert`, `key`, `passphrase`) presents a client certificate for gateways that require mutual TLS. `oclitellmac` exposes it as `providerOptions.tls`.
- `Provider.Settings.cache.warming` (boolean or `{ interval, duration }`) sends keep-alive requests so the prompt cache does not expire; overrides the top-level `warming` config. `oclitellmac` exposes it as `providerOptions.cacheWarming`.
- `Model.Compatibility` adds `requireSignature` (Anthropic Messages: drop unsigned thinking blocks) and `supportsSystemUpdates` (model-only). `Model.Capabilities.freeform` declares freeform tool-input formats. Not used by `oclitellmac`.
- `Model.Info.experimental.speed` / `promotion` describe speed tiers and temporary prices. Not used by `oclitellmac`.
- A provider `timeout` now also applies to image, video, speech, transcription, embedding and compaction requests.
- Cache policy: an object `cache` policy now overrides only the placements it sets; the route-specific allowlist moved into each API definition. `compatibility.cacheFormat` still forces breakpoints on the OpenAI chat route.
- Session hooks: `http.request` can answer a request by setting `event.response`; new `experimental.model.resolve` (per-request model switch, used for router models) and `fork` hooks; `session.form` is available to server plugins. Not used by `oclitellmac`.
- `plugin.use` policies now match what npm actually installs; a Git or URL plugin needs an allow rule for its exact source.
- Plugins installed as `name@latest`, a version range or a Git branch are checked for updates on startup and every 24 hours.

### Changes from `v2.1.4` to `v2.2.5` relevant to `oclitellmac`

- `Provider.Settings.cache.ttl` sets the prompt-cache lifetime; model variants cannot change it. `oclitellmac` exposes it as `providerOptions.cacheTTL`.
- `Model.Info.type` (`chat`, `image`, `decision`, …): non-chat models are hidden from session model selection, and image models enable the built-in `image_generate` tool. `@opencode/ai/providers/openai-compatible/images` is bundled. `oclitellmac` maps `image_generation` models to it.
- A local plugin directory whose `package.json` has `name` and `exports` resolves through `exports`. `oclitellmac` can be registered by its project root.
- TUI plugin slots that render bare text now throw inside the plugin boundary. `oclitellmac` wraps all text in `<text>` and is unaffected.
- `@opencode/plugin` 2.2.x requires `@opentui/*` >= 0.8.0 as peers.
- Plugin context: `ctx.generate` is deprecated in favour of `ctx.experimental.generate`, `session.wait` moved to experimental, and `session.hook("experimental.idle")` is new. Not used by `oclitellmac`.
- The OpenAI Chat route now sends the `verbosity`, `service_tier`, `parallel_tool_calls`, `metadata` and `safety_identifier` options, which were previously dropped.

### Changes from `v2.0.24` to `v2.1.4` relevant to `oclitellmac`

- `Provider.Info.compatibility` is inherited by every model; model compatibility overrides individual fields. `oclitellmac` sets `supportsPromptCacheKey` there.
- `compatibility.cacheFormat` (`anthropic`, `alibaba`) makes the OpenAI chat builder emit `cache_control`. `oclitellmac` exposes it as `cacheBreakpointModels`.
- Provider setting `encoding` (`zstd`, `gzip`, `none`) compresses JSON request bodies. `oclitellmac` passes it through `providerOptions.encoding`.
- Default `chunkTimeout` raised from 5 to 15 minutes.
- `@opencode/ai/providers/anthropic-compatible` is now bundled. `oclitellmac` keeps using `anthropic`.
- `@opencode/plugin` 2.1.4 requires `@opentui/*` >= 0.6.8 as peers.
- MCP tool results with media types the model cannot receive inline are converted to text or saved to a file instead of breaking the session (fix for upstream issue #54798, released in `v2.1.3`).

## yuseferi changes from `v0.8.0` to `v1.13.1`

yuseferi became a dual OpenCode 1 / OpenCode 2 plugin (`src/plugin/v2.ts`). Changes relevant to `oclitellmac`:

- Models that LiteLLM reports with `mode: "responses"` use a Responses-API package per model.
- `temperature` is declared only when `supported_openai_params` lists it; `cacheFormat: "anthropic"` is inferred when it lists `cache_control`.
- Reasoning-effort inference fills in the baseline `low`/`medium`/`high` levels from sparse flags, honours explicit lists and disabled levels, and restricts known GPT-5 Pro models.
- Model names prefer `model_info.display_name`, with optional `modelNameTemplate` and `formatModelNames`.
- Options `includeModels` / `excludeModels`, `modelCapabilities`, `modelCompatibility`, custom headers, a separate management host with custom endpoints.
- Authentication through the OpenCode 2 connect dialog (integration), LiteLLM SSO and direct OIDC.
- Stale-while-revalidate model cache, periodic re-discovery and pickup of providers registered after setup.

For the comparison with `oclitellmac`, [read here](field-coverage-comparison.md#9-feature-comparison-with-yuseferi).

## Notable upstream changes since the previous source pin

Previous pin: `repos/opencode` at `b2baddcd3` (`latest-1872-gb2baddcd3`);
`repos/opencode-litellm@yuseferi` at `9d40f3a8` (`v0.3.1`).

- **opencode**: `litellmProxy` provider option and the `_noop` tool-injection
  workaround were removed entirely (`7f7eb2e7f`, "remove LiteLLM workarounds
  ported upstream, requires LiteLLM v1.85.0-rc.2+"). The underlying
  tool-call-history validation issue was fixed natively in LiteLLM itself.
  `oclitellmac` no longer sets this option (see
  [field-coverage-comparison.md §1a](field-coverage-comparison.md)).
- **opencode**: model schema gained `status: "active"` (`00c324829`),
  `options.headerTimeout` (`f965db9e1`), widened `interleaved` field values
  (`ab701d20e`, `a1ab489e6`), and optional (independently settable)
  `modalities.input` / `modalities.output` (`0bfa55b62`).
- **opencode**: the config/provider schema relocated from
  `packages/opencode/src/config/provider.ts` to
  `packages/core/src/v1/config/provider.ts` as part of a broader
  Effect-based core rewrite; the classic `config` plugin hook and the
  `opencode.json` schema shape are unaffected.
- **yuseferi**: fixed a cost-unit bug — LiteLLM's `/v1/model/info` reports
  `input_cost_per_token` / `output_cost_per_token` in USD per single token,
  but OpenCode's `cost.input` / `cost.output` config fields are USD per
  **million** tokens. yuseferi's fix (`907b496`) multiplies by `1_000_000`
  before writing the `cost` block. `oclitellmac` and `config-generator` had
  the same bug; both are fixed to match (see
  [field-coverage-comparison.md §2a](field-coverage-comparison.md)).
- **yuseferi**: added reasoning-effort `variants` derived from LiteLLM's
  `supports_<level>_reasoning_effort` flags (`34db713`). `oclitellmac` and
  `config-generator` now populate `variants` the same way.
- **yuseferi**: added multi-provider support, matching multiple
  differently-named LiteLLM providers in one config (`8d446d1`) — already
  covered by `oclitellmac`'s multi-endpoint design; no change needed.
