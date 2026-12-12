# Splash Control repository and app migration — 2026-12-12

## Summary

The canonical Splash Control implementation is now maintained only in:

`/Users/naga/Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation`

The earlier `Splash-Control` and `Splash-Control-Review` checkouts under
`/Users/naga/Documents/ChatGPT/oMLX Config/` were removed after the audited
`6cffd6d` revision, pending GGUF fixes, approved icon, and installer changes
were verified byte-for-byte and committed in the canonical tree.

## Checkpoints

| Item | Value |
| --- | --- |
| Previous canonical | `a4d6453` |
| Audited basis | `6cffd6d` |
| Integrated canonical | `7631a3b` |
| Old ChatGPT review checkout | Removed after migration verification |
| Old interrupted ChatGPT checkout | Removed; its pre-audit work was superseded by the audited implementation |

## Migrated scope

- Audited Python launcher, catalog, client, policy, managed-start, installer and
  update behavior.
- Generated split-GGUF `source_parts` provenance and exact staged-link checks.
- Shared-policy save/load behavior for confirmed unsupported capabilities.
- Native SwiftPM Splash Control app and approved app icon resources.
- Packaging, signed app generation, temporary install and rollback rehearsal.
- CLI, user, developer, compatibility, security and rollback documentation.
- Integration, verification and native UI evidence reports.

## Application destination

The companion bundle is built from the canonical checkout:

`/Users/naga/Documents/GHC Conversions/Documents/oMLX Splash Wrapper Implementation/.build/package/Splash-Control.app`

The installer now supports:

```sh
scripts/install.sh \
  --system-app \
  --app-bundle "$PWD/.build/package/Splash-Control.app" \
  --json
```

`--system-app` records `/Applications/Splash Control.app` in the installation
manifest and keeps companion CLI/payload state under
`~/.omlx/splash-control/`. Without `--system-app`, the original
`~/Applications` destination remains the default.

## Verification

- Python: 80 fixture/unit tests executed; 78 passed and 2 loopback tests skipped
  by the host socket sandbox.
- Swift: 4 tests passed.
- CLI docs: generated reference matched.
- Icon: approved 1024×1024 RGBA master, ten representations, ICNS and SHA-256
  manifest verified.
- Bundle: fresh arm64 app built, Info.plist linted, ad hoc signature strictly
  verified, and icon resource matched the source ICNS.
- Install rehearsal: signed app copy, entrypoints, registered-uninstall guard,
  rollback and uninstall passed under an isolated temporary home.
- System app: installed under `/Applications/Splash Control.app`; CLI
  `splash-control 0.1.0` and strict app signature verified.
- Git: migration committed and canonical working tree returned clean.

## Live boundaries

The approved live window temporarily registered the wrapper and applied 32K
caps to Qwen4, Inkling and dense Qwen3.8. Each model completed a short
inference request through the wrapper, after which the exact original
settings and launcher path were restored. See
`2026-12-12-live-smoke.md` for measured evidence.

Native Finder, Dock, Command-Tab, and Splash Control window inspection remain
unverified. Enabling the VS Code setting made Computer Use available, but the
macOS privacy checks still identify the separate hidden identity
`/Users/naga/.copilot/computer-use/Copilot Computer Use.app`; that app requires
its own Accessibility and Screen Recording grants.
