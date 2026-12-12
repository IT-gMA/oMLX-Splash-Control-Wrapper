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
- Git: migration committed and canonical working tree returned clean.

## Live boundaries

The migration did not register the wrapper, change oMLX settings, restart the
server, or load a model. A write probe to `/Applications` was denied by the
active sandbox with `Operation not permitted`, so the system-wide app copy was
not attempted. This sandbox boundary is separate from macOS Accessibility or
Screen Recording.

The prepared dry-run/install path is ready for a future approved session with
write access to `/Applications`. Live 32K model residency and native Finder,
Dock or Command-Tab appearance are not inferred from package or fixture tests.
