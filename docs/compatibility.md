# Compatibility Matrix

Last updated: 2026-12-12

| oMLX | Splash | Platform | oMLX launch contract | Splash flags | Admin lifecycle | Resolver | Launcher | CLI/help | SwiftUI | Live runtime | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `0.8.6rc1` / `9f86abb` | `1.8.0` / `9075511` | macOS `27.2.1`, M5 Pro 48 GB | Discovered in installed source | Discovered from docs and executable help | Live Load/Unload and auth verified | Read-only metadata and isolated suite | Live activation, restart, rollback and staged-identity fixtures | Generated docs and direct official help comparison | Arm64 bundle, six tests, native lifecycle UI | Lifecycle passed; runtime residency pending Gate F | partial |
| Unknown | Unknown | Any | Must re-fingerprint | Must re-check | Must re-check | N/A | No injection | Canonical help only | Read-only | Not run | untested |

## Capability Matrix

| Capability | Version evidence | Current implementation |
| --- | --- | --- |
| oMLX Splash child staging and loopback lifecycle | oMLX `v0.8.6rc1` | Verified source contract |
| PLE `auto`/`off`/fixed | Splash `1.8.0` | Resolver preview and streaming launcher fixtures; full-residency fit is pending |
| Routed expert `auto`/`off`/fixed | Splash `1.8.0` | Resolver preview and streaming launcher fixtures; full-residency fit is pending |
| Runtime PLE counters | Splash `1.8.0` `/status` | Pending verified access to child runtime counters; forwarded policy and load lifecycle are verified |
| Runtime expert store/counter evidence | Splash `1.8.0` `/status` | Pending verified access to child runtime counters; forwarded policy and load lifecycle are verified |
| oMLX forwards expert/PLE flags | oMLX `v0.8.6rc1` | No |
| Qwen4 PLE architecture/table | Bounded live safetensors headers | `12,800,286,722` bytes verified in local checkpoint |
| Qwen4 MoE expert bytes | Bounded live safetensors headers | `18,119,393,280` bytes verified in local checkpoint |
| Inkling expert bytes / no PLE | Bounded live safetensors headers | `13,759,434,752` routed bytes; PLE unsupported |
| GGUF tensor geometry | Official ggml IDs and bounded local descriptors | Verified synthetic Q8_0/F16 and real dense custom-quant unknown |
| Native oMLX false-to-Splash migration | Spec requirement | Not activated |

## Release Candidates

A new release is untested until the candidate pair passes the maintenance runbook. oMLX candidate `v0.8.6rc1` is installed and pinned; the API metadata alone is not used to label it stable. Splash `1.8.0` is the latest stable target observed.

## Known Gaps

- Issue `jundot/omlx#6308`: oMLX can omit an explicit Splash context cap after its conservative estimate; unresolved in pinned oMLX.
- Discussion `jundot/omlx#5128`: no upstream forwarding for PLE/expert memory flags.
- Live wrapper activation, official server restart, Load, Unload, Stop & Unload,
  rollback, and native app lifecycle smoke have passed for the validated local
  pairing. Actual runtime residency proof and broader benchmarks remain pending.
- Dispatcher installation remains optional. Temporary-HOME install/rollback
  and the installed production path have both been exercised.
