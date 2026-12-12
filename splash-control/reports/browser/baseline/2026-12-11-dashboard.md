# Dashboard Baseline

Captured through the shared VS Code integrated browser: 2026-12-11

## Status

- oMLX `0.8.6rc1` running on `127.0.0.1:8000`
- Server uptime approximately 7 hours 40 minutes during capture
- Session serving counters at zero; historical usage existed
- No active models
- Unload All disabled
- OpenAI and Claude endpoints displayed with unchanged loopback base URL
- Runtime cache observability active, with no indexed Splash runtime cache at baseline

## Models

- 13 discovered models
- Target row `strikke/Qwen4-35B-A3B-oQ4e-mtp` visible and not loaded
- Search, sort, settings, load-control, and delete controls present
- The initial model page briefly rendered a loading/empty state before asynchronous data populated; the final populated state showed 13 models

## Integration Settings

- Splash path `/opt/homebrew/bin/splash`
- Splash 1.8.0 detected
- KV precision int8
- Activation precision bf16
- Memory and SSD cache fields empty (automatic behavior)
- Concurrent requests 1
- Neural Engine prefill off

## Qwen4 Model Settings

The Qwen4 modal showed:

- Context Window 524288
- Max Tokens 131072
- External engine enabled and Splash selected
- SSD N-gram Offload checked
- MoE Expert Offload checked
- Resident experts 70%
- KV cache compression still displayed as Affine8
- Acceleration and Memory Saving sections explicitly state that those settings do not apply while an external engine serves the model

## Evidence Limitation

Integrated-browser screenshots were inspected and shown in the session. The tool did not expose a stable local file path for copying those captures into the repository. This report records only sanitized rendered facts; a future browser baseline run should use a screenshot export path when available. No native-app claim is inferred from this dashboard evidence.

## No Mutations

No dashboard settings were changed, saved, loaded, unloaded, or submitted. The settings modal was closed with Cancel.
