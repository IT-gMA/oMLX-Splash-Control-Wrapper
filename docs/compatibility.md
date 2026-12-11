# Compatibility Matrix

Last updated: 2026-12-12

| oMLX | Splash | Platform | oMLX launch contract | Splash flags | Admin lifecycle | Resolver | Launcher | CLI/help | SwiftUI | Live runtime | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `0.8.6rc1` / `9f86abb` | `1.8.0` / `9075511` | macOS `27.2.1`, M5 Pro 48 GB | Discovered in installed source | Discovered from docs and executable help | Read-only discovery verified live; load not run | 66-test suite pass | Implemented, fake-binary tested; not activated | Implemented + generated docs; dispatcher tested with fake CLI | Builds; 3 Swift tests pass; not packaged/installed | Not run (approval-gated) | partial |
| Unknown | Unknown | Any | Must re-fingerprint | Must re-check | Must re-check | N/A | No injection | Canonical help only | Read-only | Not run | untested |

## Capability Matrix

| Capability | Version evidence | Current implementation |
| --- | --- | --- |
| oMLX Splash child staging and loopback lifecycle | oMLX `v0.8.6rc1` | Verified source contract |
| PLE `auto`/`off`/fixed | Splash `1.8.0` | Resolver + launcher implemented; live runtime not run |
| Routed expert `auto`/`off`/fixed | Splash `1.8.0` | Resolver + launcher implemented; live runtime not run |
| Runtime PLE counters | Splash `1.8.0` `/status` | Surfaced read-only via status JSON; not yet interpreted |
| Runtime expert store/counter evidence | Splash `1.8.0` `/status` | Surfaced read-only via status JSON; not yet interpreted |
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
- No live wrapper proof, runtime residency proof, or benchmark exists yet. Installer/rollback rehearsed against temporary HOME fixtures only; live activation (settings registration, optional PATH dispatcher, server restart, model load) remains approval-gated and not run.
