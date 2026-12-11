# Splash Control for oMLX

Splash Control is an independent companion for oMLX's Splash external-engine integration. It resolves PLE and routed-expert memory policy without forking or patching oMLX or Splash, and exposes the same resolver through CLI and native SwiftUI surfaces.

## Status

Development is in progress. Phase 0 discovery is complete for installed oMLX `0.8.6rc1` and Splash `1.8.0`. The live oMLX server remains on the original `/opt/homebrew/bin/splash` launcher. No dispatcher, wrapper activation, dependency install, model reload, or upstream update has been performed.

## Boundaries

- oMLX remains the inference provider and owns endpoints, auth, scheduling, model lifecycle, and Splash child lifecycle.
- Splash Control never starts a competing inference server.
- The official oMLX app and Splash executable are read-only upstream resources.
- Live activation and installation require explicit user approval.

## Development

Run the pure Python tests without dependencies:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The authoritative local specification is `IMPLEMENTATION_PLAN.md`. Current state and resumable next steps are in `PROGRESS.md` and `SESSION-HANDOVER.md`.
