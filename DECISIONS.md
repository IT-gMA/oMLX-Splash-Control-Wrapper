# Decisions

## 2026-12-11: Canonical repository

The dedicated project directory is the sole source workspace. Installed runtime locations under `~/.omlx`, the official app bundle, and the Homebrew Splash executable are not source workspaces.

## 2026-12-11: No upstream patching

Splash Control will wrap and observe official binaries. It will not patch, rebuild, re-sign, replace, or inject into `/Applications/oMLX.app` or `/opt/homebrew/bin/splash`.

## 2026-12-11: One resolver contract

CLI and SwiftUI consume JSON emitted by one Python core. Neither interface owns a second memory-policy implementation.

## 2026-12-11: Upstream argv remains authoritative

In launcher mode, existing oMLX arguments are preserved by position and value. Splash Control adds only compatible memory-policy flags that are absent, and fails when protected or duplicate flags make policy ambiguous.

## 2026-12-11: Percent means resident

A value such as `70%` means 70% of verified routed-expert bytes resident and 30% nonresident. The strict full-resident threshold is implemented with integer multiplication: only a requested fixed byte count strictly greater than 95% resolves to Splash `off`.

## 2026-12-11: Profile opt-in is explicit

The target model has no active profile and keeps a base setting of 70% / PLE on. Existing native false values on other models are not imported into Splash policy until inheritance is explicitly approved for that model.

## 2026-12-11: Help does not require services

All help and offline documentation commands must bypass model discovery, network, auth, compatibility gates, and writes. Runtime commands may perform read-only discovery and verified management calls only.

## 2026-12-11: Temporary state is fail-closed

A pending per-model override is consumed only after exact model/checkpoint identity and a supervised load are verified. Ambiguous state never spills to another model.

## 2026-12-11: Unknown GGUF geometry remains incomplete, never estimated

Only verified ggml type IDs and block geometry contribute exact bytes. Unknown custom types can identify a checkpoint and its capability as unsupported for a dense architecture, but matching routed-expert or PLE stores remain `unknown`; neighboring offsets are not used as guessed storage sizes.
