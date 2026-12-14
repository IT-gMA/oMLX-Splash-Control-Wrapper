# Compatibility Matrix

Last updated: 2026-12-14

| oMLX | Splash | Platform | oMLX launch contract | Splash flags | Admin lifecycle | Resolver | Launcher | CLI/help | SwiftUI | Live runtime | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `0.8.6rc1` / `9f86abb` | `1.8.0` / `9075511` | macOS `27.2.1`, M5 Pro 48 GB | Discovered in installed source | Discovered from docs and executable help | Live Load/Unload and auth verified | Read-only metadata and isolated suite | Live activation, restart, rollback and staged-identity fixtures | Generated docs and direct official help comparison | Arm64 bundle, six tests, native lifecycle UI | Lifecycle passed; runtime residency pending Gate F | partial |
| `0.8.6rc1` / `9f86abb` | `1.8.1` / `2589261` | macOS `27.2.1`, M5 Pro 48 GB | Same reviewed oMLX integration | Expert and PLE flags present in installed executable help | Live Qwen4 Load and Unload passed | Existing checkpoint policy | Reviewed Homebrew payload and fresh launch receipt | CLI help checked | Unchanged | Lifecycle passed; runtime residency not verified | partial |
| `0.8.6rc2` / `640b13b` | `1.8.1` / `2589261` | Apple Silicon, M5 Pro 48 GB | Source reviewed; v3/v4 model settings accepted | Adaptive, not forced, INT8 activations | Qwen4 load and unload passed twice | Checkpoint-bound overrides | Protected argv retained | CLI help and suites passed | Native settings in Memory | Two short Qwen4 completions passed; residency unverified | partial |
| Unknown | Unknown | Any | Must re-fingerprint | Must re-check | Must re-check | N/A | No injection | Canonical help only | Read-only | Not run | untested |

## Capability Matrix

| Capability | Version evidence | Current implementation |
| --- | --- | --- |
| oMLX Splash child staging and loopback lifecycle | oMLX `v0.8.6rc1` | Verified source contract |
| PLE `auto`/`off`/fixed | Splash `1.8.0` | Resolver preview and streaming launcher fixtures; full-residency fit is pending |
| Routed expert `auto`/`off`/fixed | Splash `1.8.0` | Resolver preview and streaming launcher fixtures; full-residency fit is pending |
| Runtime PLE counters | Splash `1.8.0` `/status` | Pending verified access to child runtime counters; forwarded policy and load lifecycle are verified |
| Runtime expert store/counter evidence | Splash `1.8.0` `/status` | Pending verified access to child runtime counters; forwarded policy and load lifecycle are verified |
| Native Main, Settings, and Help visual hierarchy | Fixture-backed SwiftUI snapshots plus installed read-only AX on Apple Silicon macOS | Aligned Memory/editor/evidence/action groups, grouped settings, typed offline Help, shared ⌘S sidebar visibility, Exact ID copy, model-folder open, and a guarded Hugging Face header link; live read-only app checks on 2026-12-14, with no model lifecycle claim |
| oMLX forwards expert/PLE flags | oMLX `v0.8.6rc1` | No |
| Qwen4 PLE architecture/table | Bounded live safetensors headers | `12,800,286,722` bytes verified in local checkpoint |
| Qwen4 MoE expert bytes | Bounded live safetensors headers | `18,119,393,280` bytes verified in local checkpoint |
| Inkling expert bytes / no PLE | Bounded live safetensors headers | `13,759,434,752` routed bytes; PLE unsupported |
| GGUF tensor geometry | Official ggml IDs and bounded local descriptors | Verified synthetic Q8_0/F16 and real dense custom-quant unknown |
| Native oMLX false-to-Splash migration | Spec requirement | Not activated |

## Release Candidates

A new release is untested until the candidate pair passes the maintenance runbook. [oMLX `v0.8.6rc2`](https://github.com/jundot/omlx/releases/tag/v0.8.6rc2) and [Splash `1.8.1`](https://github.com/incoai/splash/releases/tag/1.8.1) are the reviewed sources for the current change. rc2 can forward optional LoRA, sparse KV and strict-thinking flags; the wrapper preserves them. Prior compatibility records are retained for rollback.

The `1.8.1` smoke test loaded and unloaded `Qwen4-35B-A3B-oQ4e-mtp` through the registered companion, without restarting oMLX or changing its settings. A fresh wrapper receipt recorded `--expert-memory 11777605632 --ple-memory auto`. The gateway remained reachable after unload. This verifies the launch contract and lifecycle, not actual memory residency or throughput.

After the official updater installed rc2, a live smoke test loaded the same
Qwen4 checkpoint through oMLX one model at a time. The first launch used
NVFP4 KV, BF16 state and activations, exact cached states, and ANE disabled.
The second used INT8 KV, FP32 state, adaptive Splash activations, INT8 cached
states, and ANE permitted by omitting `--disable-ane`. Each launch had a fresh
receipt, generated a 12-token completion and unloaded successfully. The
pre-test companion preferences were restored. These tests do not establish
actual ANE use, residency, or throughput, and BF16 KV was not exercised live.

## Known Gaps

- Issue `jundot/omlx#6308`: oMLX can omit an explicit Splash context cap after its conservative estimate; unresolved in pinned oMLX.
- Discussion `jundot/omlx#5128`: no upstream forwarding for PLE/expert memory flags.
- Live wrapper activation, official server restart, Load, Unload, Stop & Unload,
  rollback, and native app lifecycle smoke have passed for the validated local
  pairing. Actual runtime residency proof and broader benchmarks remain pending.
- Dispatcher installation remains optional. Temporary-HOME install/rollback
  and the installed production path have both been exercised.
