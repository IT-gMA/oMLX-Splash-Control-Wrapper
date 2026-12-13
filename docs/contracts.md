# Integration Contracts

## Supported Baseline

| Component | Installed | Verified commit/tag | Status |
| --- | --- | --- | --- |
| oMLX app | `0.8.6rc2` | `v0.8.6rc2`, `640b13b8636de7cfcf0ec0ec9ab467dc4537f99f` | Live load, inference and unload verified with Splash 1.8.1 |
| Splash | `1.8.1` | `1.8.1`, `2589261feaeb32d6b50e64ae95ca90ea1c9f4e4d` | Live wrapped child integration verified with oMLX rc1; see [compatibility](compatibility.md) for pair-specific evidence |
| macOS | `27.2.1` | Apple arm64 | Discovered |

## Ownership

oMLX owns the public inference endpoint, admin dashboard, authentication, model discovery, profiles, scheduling, load/unload lifecycle, Splash child supervision, request routing, and staged model identity. Splash owns child-process memory planning and inference. Splash Control owns offload policy resolution, preview, companion config, diagnostics, CLI/GUI presentation, release checking, and approved wrapper activation.

Splash Control never starts Splash as a competing server. Live `splash-serve` requests target oMLX's existing admin model lifecycle and wait for a verified launcher invocation before reporting loaded state.

## Installed oMLX Contracts

- Official binary: `/Applications/oMLX.app/Contents/MacOS/omlx-cli`
- Current public symlink: `~/.local/bin/omlx` -> official CLI
- Auxiliary app-owned shim: `~/.omlx/bin/omlx` -> official CLI with base-path export
- Current server: `127.0.0.1:8000`
- Public health: `GET /health`
- Status: `GET /api/status`
- Model status: `GET /v1/models/status`
- Admin discovery: `GET /admin/api/models`
- Admin activity: `GET /admin/api/activity`, with totals nested under `active_models`
- Admin load: `POST /admin/api/models/{model_id}/load`, main bearer API key accepted for loopback CLI use
- Admin unload: `POST /admin/api/models/{model_id}/unload`, the installed admin dependency accepts a session cookie or the main bearer key
- Profiles: `GET/POST /admin/api/models/{id}/profiles`, apply via `POST /admin/api/models/{id}/profiles/{name}/apply`

Splash eligibility in the CLI catalog and native library comes from each
discovered model's `external_engines` entry with ID `splash`. A negative verdict
with a `draft_repo` identifies the missing DFlash2 draft. oMLX's `is_helper`
flag identifies draft helpers when there is no Splash target or missing-draft
verdict. Missing or unusable compatibility
data, including offline settings, yields `unknown`. The companion does not infer
eligibility from checkpoint names, the separate native `dflash_compatible`
flag, saved engine assignment, or an upstream release announcement. New
families are picked up when the installed oMLX and Splash pair reports them.
This discovery result is not a guarantee that the checkpoint will load or that
companion memory-policy controls are supported.

Load and Reload require that live positive verdict. With no saved assignment,
the verified oMLX baseline automatically routes GGUF to Splash. Other routes
that need a saved selection require explicit consent (`serve --assign-splash`);
the companion sends only `external_engine: splash` through oMLX's
`PUT /admin/api/models/{id}/settings`. The selection persists in oMLX, which
also owns any active-profile reconciliation. The first load without a custom
memory policy binds the exact checkpoint fingerprint and adds no flags.

The companion checks for other loaded or loading inference models before each load. Native utilities marked virtual are excluded. Load returns only when oMLX's `get_engine` completes. If the model is already loaded and not pending unload, oMLX returns a matching no-op response. Unload may return HTTP 202 while active requests for that exact model are aborted and oMLX finishes teardown asynchronously. The CLI requires `--stop-active` to request cancellation intentionally.

## Splash Launch Contract

Protected arguments from pinned oMLX must remain present and ordered compatibly:

- binary absolute path and `serve`
- `--model <staged-repo-id[:variant]>`
- `--offline`
- `--draft-model <absolute-path>`
- `--host 127.0.0.1`, `--port <dynamic-port>`
- `--no-webui`, `--idle-release off`
- `--kv-format <inherited>`
- inherited activation, model alias, language-only, context, max-memory, ANE, concurrency, and prefix-cache arguments

The wrapper may append compatible `--expert-memory` and `--ple-memory` only when the corresponding capability is known, no upstream argument already owns the field, and the exact selected model/checkpoint is verified. It may override the five runtime settings below when an explicit model-bound override is present. All other arguments, including rc2's optional LoRA, sparse KV, and strict-thinking flags, are preserved.

Never remove `--offline`, replace the staged model, change listen host, expose `SPLASH_API_KEY`, or freeform-forward arbitrary flags.

oMLX resolves context and sampling from its model settings and the parameters
it supports per request. The wrapper does not set either one. Legacy context
values in companion preferences are ignored on read.

### Model-bound Splash runtime overrides

These are child-start options, not request parameters. Set them before Load
or use an explicit Reload to apply them to an already-running model. Auto
preserves oMLX's own launch argument, or Splash's default if oMLX omitted it.
The wrapper does not edit the oMLX global settings to implement these controls.

| Setting | Verified Splash 1.8.1 launch contract |
| --- | --- |
| KV cache | `--kv-format bf16\|int8\|nvfp4`; NVFP4 is only supported for verified Qwen4-35B-A3B. |
| Recurrent state | `--state-format fp32\|bf16` |
| Activations | `--activations bf16` forces BF16. Splash's explicit `auto` allows adaptive INT8 on eligible M5-or-later paths; no forced INT8 value exists. Inherit/Auto in the wrapper is distinct from explicitly selecting Splash's adaptive mode. |
| Cached state | `--cached-states exact\|int8`; Exact uses the running state's precision. |
| ANE prefill | No emits `--disable-ane`; Yes permits ANE by removing that flag, but Splash decides whether the hardware and model can use it. |

oMLX estimates its memory budget before the wrapper applies a model override.
Denser settings can increase memory use, and Splash may refuse a load that
does not fit. The wrapper leaves the upstream context cap and memory limit
unchanged.

## Exact Identity

`omlx.engine.splash.splash_repo_id(model_id)`:

1. Replace runs of characters outside `[A-Za-z0-9._]` with `-`.
2. Collapse repeated dots, strip `-.`, truncate to 87 characters.
3. Append the first 8 hex digits of SHA-1 over the exact UTF-8 model ID.
4. Prefix `omlx/`.

For `Qwen4-35B-A3B-oQ4e-mtp`, the observed staged repo is `omlx/Qwen4-35B-A3B-oQ4e-mtp-dccbbf48`.

## Splash 1.8.0 Memory Semantics

- PLE `auto`: automatic full-table streaming with host row cache sized by Splash; entire table remains file-backed.
- PLE fixed size: exact host row-cache/store request; Splash may reject unsupported or too-small values.
- PLE `off`: fully resident table.
- Expert `auto`: Splash-managed store inside the planner's memory budget.
- Expert fixed size: exact store, does not grow or give memory back.
- Expert `off`: fully resident routed experts.
- Expert `70%` is companion input, converted to exact bytes; Splash itself accepts bytes, not percent.
- A fixed request resolves to `off` only when `requested_bytes * 100 > expert_bytes * 95` and memory fit is known.

Companion size grammar may support `K`, `M`, `G`, `T` as binary, `KB/MB/GB/TB` as decimal, and `KiB/MiB/GiB/TiB` as binary. This is deliberately explicit rather than relying on locale or floating point.

## Capability States

Each PLE and MoE result is one of `supported`, `unsupported`, or `unknown`. Unknown and unsupported modes never receive a guessed flag. A confirmed non-PLE model ignores PLE intent with an informational status; confirmed unsupported MoE or unknown denominator rejects percent/fixed expert residency with a diagnostic.

## Precedence

Field-specific precedence:

1. Protected upstream argv and engine constraints
2. Explicit CLI/GUI dry-run override
3. Saved companion model override
4. Effective oMLX per-model settings
5. Existing global Splash arguments
6. Splash native defaults

Saved oMLX model settings remain unchanged. Existing per-model settings with `false` are not inherited for a new Splash model until migration inheritance is explicitly approved.

## Runtime Evidence

Readiness comes from oMLX load state plus Splash runtime evidence. Requested or estimated values are never labeled measured. Supported Splash `/status` evidence includes:

- `maximum_context_tokens`
- `memory_plan.budget.context_bounds`
- `streamed_experts.*`
- `streamed_table.*`
- memory actual/peak, disk/cache counters, concurrency and active-request status

The companion must surface stale or unavailable metrics as unknown, not zero.

## Metadata and Catalog Contract

- oMLX discovery rows supply exact `id`, absolute `model_path`, effective `settings`, load state, and model format/type. Live discovery data is preferred over local file fallback.
- Offline settings accept the verified v3 (oMLX rc1) and v4 (oMLX rc2) `~/.omlx/model_settings.json` schemas. oMLX stores the applied profile values directly in the model record. The companion checks the active profile reference and uses the already-applied values. Exposed request-time profile models need independent validation.
- The companion reproduces oMLX's staged SHA-1 identity exactly and accepts an optional documented split variant after `:` only when the base staged ID matches.
- Safetensors headers are bounded to 64 MiB per shard. Tensor descriptor offsets must fit the physical data section and duplicate names are rejected.
- GGUF accepts only v2/v3 headers within the same bounded limit. Tensor type IDs and block sizes come from verified ggml geometry; unknown quant types are retained as unknown with zero counted bytes. Store capability is `unknown` when any matching store tensor uses an unverified type.
- Generated oMLX GGUF folders may name split `parts` in a source snapshot. Lexical traversal is rejected; a Hugging Face snapshot symlink may resolve only within its `models--...` repository root.
- `checkpoint_bytes` is physical file size. `tensor_bytes` is the sum of verified tensor extents and may exclude explicitly warned unknown GGUF types. `routed_expert_bytes` and `ple_table_bytes` are returned only for verified, known store layouts.

## Current Unsupported/Blocked Contracts

- Native GUI builds as a local arm64 app with an ad hoc signature.
- Live wrapper activation is verified for the pinned local pairing; its
  optional registration workflow remains an explicit, reversible action.
- Transient per-load correlation is unavailable. Saved policies bind the exact checkpoint across restarts.
- oMLX's context planner limitation from issue #6308 remains unresolved upstream; Splash Control must not promise recovery of a cap oMLX removed.
