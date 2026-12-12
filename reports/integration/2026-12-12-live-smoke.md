# Splash Control live 32K smoke test — 2026-12-12

## Scope

Installed companion: `/Applications/Splash Control.app`

Tested exact oMLX Splash models at a temporary 32,768-token cap:

- `Qwen4-35B-A3B-oQ4e-mtp`
- `Inkling-2-Mini-oQ4e-mtp`
- `Qwen3.8-27B-oQ3e-mtp`

The same saved request was used for all models: 70% resident routed-expert
bytes plus PLE SSD/automatic row cache. Confirmed unsupported fields were
ignored without aborting save or load.

## Results

| Model | Forwarded policy | Context | Visible result | Latency | Pressure |
| --- | --- | ---: | --- | ---: | --- |
| Qwen4 | `--expert-memory 12683575296 --ple-memory auto` | 32,768 | `7` | 580.1 ms | OK |
| Inkling | `--expert-memory 9631604326`; PLE omitted | 32,768 | `1` | 2,064.6 ms | OK |
| Qwen3.8 oQ3e | Both unsupported flags omitted | 32,768 | `7` | 730.4 ms | OK |

All three wrapper launch receipts matched the inspected checkpoint
fingerprints and the expected forwarded context. oMLX advertised 32,768 after
each load. Swap remained unchanged or lower throughout:

- Baseline before test: 356.06 MiB used.
- Final restored state: 348.06 MiB used.

The Qwen4 launch had a 26,489,158,062-byte forwarded budget; Inkling had
20,943,970,219 bytes; dense Qwen3.8 had 19,953,363,391 bytes.

## Argument provenance

- Qwen4 and Inkling Splash server/native-worker commands retained the exact
  expert byte value from the wrapper.
- Qwen4's PLE `auto` was present in the wrapper receipt. Splash parsed `auto`
  as its automatic/default policy and did not retain a literal `--ple-memory`
  token in the normalized native-worker argv.
- Inkling's unsupported PLE request produced no PLE argument and did not fail.
- Dense Qwen3.8 produced no expert or PLE argument and did not fail.

These observations verify policy routing and engine launch. They do not prove
runtime PLE page residency, expert-slot distribution, hit rates, or peak
full-context capacity; those require a verified Splash counters/status
interface.

## Safety and restoration

The test backed up the original files under the owner-only companion backup
directory, stopped oMLX during idle state, changed only:

1. `integrations.splash_path`
2. Three `max_context_window` fields

After the tests:

1. Each inference model was unloaded.
2. oMLX was stopped normally.
3. Both original JSON files were restored byte-for-byte.
4. Their original SHA-256 values were rechecked.
5. oMLX was restarted normally.

Original `splash_path` is `/opt/homebrew/bin/splash`. Original contexts are
Qwen4 524,288, Inkling 465,920, and dense Qwen3.8 unset. No target inference
model remained loaded, active, or queued.

## Native app verification

The system bundle and installed CLI were verified outside the UI:

- Bundle identifier: `local.splash-control.omlx`
- Icon registration: `SplashControl.icns`
- CLI version: `splash-control 0.1.0`
- Strict app signature: PASS
- Installed payload matched canonical Python core: PASS
- oMLX discovery: 14 catalog entries, 3 target models available and unloaded

Computer Use later launched and drove the native app successfully after the
dedicated hidden helper identity
`/Users/naga/.copilot/computer-use/Copilot Computer Use.app` received
Accessibility and Screen Recording. It selected all three target models,
inspected the Memory and Runtime tabs, clicked each native Load confirmation,
and ran Doctor after restoration. See
`reports/native-ui/2026-12-12-computer-use-smoke.md` for the UI evidence and
documented usability gaps. Finder, Dock, and Command-Tab appearance remain
separate visual checks.
