# Progress

Last updated: 2026-12-11

## Current Phase

Phase 0 discovery and compatibility gate is complete enough to begin Phase 1. Live activation is not approved and has not been attempted.

## Verified Environment

- Canonical repository: `/Users/naga/Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation`
- oMLX app: `/Applications/oMLX.app`, version `0.8.6rc1`, build `4147`
- oMLX CLI: `/Applications/oMLX.app/Contents/MacOS/omlx-cli`
- Splash: `/opt/homebrew/bin/splash`, version `1.8.0`
- oMLX server: loopback `127.0.0.1:8000`, running, no model loaded at baseline
- Python `3.13.14`, Swift `6.4.2`, Xcode `27.2`
- Target model: `Qwen4-35B-A3B-oQ4e-mtp`, exact local path and settings verified
- Current `splash_path`: `/opt/homebrew/bin/splash` (unchanged)

## Phase 0 Findings

- oMLX `v0.8.6rc1` stages the exact model as a private Hugging Face cache ID and launches Splash offline on loopback.
- `_serve_command` preserves oMLX-owned host, port, draft, cache, context, KV, activation, ANE, concurrency, and model identity arguments.
- Pinned oMLX does not forward `--expert-memory` or `--ple-memory`.
- Splash `1.8.0` supports `--expert-memory`, `--ple-memory`, `--ple-file-cache`, `/status` streamed table/expert counters, and exact binary size grammar.
- The target's native oMLX settings are PLE `true`, MoE offload `true`, resident fraction `0.7`, external engine `splash`, context `524288`.
- The dashboard correctly shows those native settings but explicitly labels Acceleration and Memory Saving as not applying while an external engine serves the model.
- Global Splash settings are INT8 KV, BF16 activations, auto memory/cache, concurrency 1, and ANE off.
- Admin model discovery and load routes accept the main API key as bearer authentication for verified local CLI use; unload currently uses the admin session dependency in installed source.
- No active model profile was selected for the target (`active_profile_name: null`).

## Implemented Slice

- `src/splash_control/resolver.py`: exact decimal/binary size parser and strict integer `>95%` expert residency transition.
- `tests/test_resolver.py`: 3 focused tests passing.

## Live Boundaries

No dependency installation, wrapper activation, settings edit, server restart, model load/unload, shell startup edit, upstream update, or companion install has occurred. Those remain approval-gated.

## Next

1. Extend the pure resolver with policy precedence, PLE handling, source labels, warnings, and JSON output.
2. Add a bounded safetensors metadata parser and exact target checkpoint fingerprints.
3. Scaffold CLI help registry around the verified parser contracts.
