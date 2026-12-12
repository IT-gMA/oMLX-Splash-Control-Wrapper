# Splash Control installation and rollback

Companion version `0.1.0` · Tested pair: oMLX `0.8.6rc1` + Splash `1.8.0`.

## What installation does (and does not do)

`scripts/install.sh` writes **only** companion-owned files:

```text
~/.omlx/splash-control/config.json          (0600)
~/.omlx/splash-control/launcher             (0755, absolute interpreter)
~/.omlx/splash-control/bin/omlx-splash      (0755)
~/.omlx/splash-control/bin/omlx             (0755, only with --install-dispatcher)
~/.omlx/splash-control/runtime/  upstream/  (0700)
~/.omlx/splash-control/payload/            (offline Python core and docs)
~/.omlx/splash-control/install-manifest.json (0600, records previous splash_path)
```

It never edits `~/.omlx/settings.json`, shell startup files, or PATH, and
never touches `/Applications/oMLX.app`, `/opt/homebrew/bin/splash`, model
files, or caches.

```sh
scripts/install.sh --dry-run --json   # preview, writes nothing
scripts/package-app.sh                # build under .build/package
scripts/install.sh --system-app --app-bundle "$PWD/.build/package/Splash-Control.app" --json
scripts/install.sh --install-dispatcher --json  # + optional dispatcher in bin/
```

`--system-app` is install-only and places the signed companion at
`/Applications/Splash Control.app` instead of `~/Applications`; the CLI and
companion payload remain under `~/.omlx/splash-control/`. The installer records
the exact app scope in its manifest so uninstall removes only that location.

## Activating the wrapper (separate, explicit step)

Live managed loads require oMLX to launch Splash through the companion:

1. Stop oMLX fully (the app may rewrite config on exit) with no active
   requests.
2. Back up `~/.omlx/settings.json` (timestamped, `0600`).
3. Set exactly `integrations.splash_path` to
   `~/.omlx/splash-control/launcher`; assert every other value is unchanged.
4. Restart oMLX through its normal lifecycle. Verify endpoint health,
   version probe, and that `omlx-splash doctor` reports the wrapper active.
5. Optionally put `~/.omlx/splash-control/bin` first on PATH for the
   `omlx splash-*` dispatcher and integrated `omlx --help`. This is a manual
   shell change; the installer never performs it.

## Rollback

1. Stop oMLX fully during an idle window.
2. Restore only `integrations.splash_path` to the value recorded in
   `install-manifest.json` (`previous_splash_path`), or restore the full
   backup only if no unrelated settings changed since.
3. Restart oMLX normally; verify the original Splash path/version probe and
   a baseline model load through the official dashboard.
4. Remove the optional PATH entry and any shell alias/function you added.
5. Optionally run `scripts/uninstall.sh` (removes companion binaries and payload; retains preferences by default;
   `--remove-data` also deletes the companion home). Keep backups and logs
   for audit unless you explicitly choose otherwise.

```sh
scripts/uninstall.sh --json           # owned files only; settings untouched
scripts/uninstall.sh --remove-data    # also delete ~/.omlx/splash-control
```

## Limitations

- Rollback restores configuration, not upstream software versions. Downgrading
  oMLX/Splash itself follows each project's official mechanism.
- Uninstall never deletes model files, caches, or other configs.
- If oMLX rewrote settings while running, prefer the single-key restore over
  a full-file restore to avoid losing intervening changes.

For an isolated install and rollback rehearsal, run
`PYTHONPATH=src python3 scripts/rehearse.py "$PWD/.build/package/Splash-Control.app"`.
The installer records the previous launcher and refuses to uninstall while oMLX
settings still reference its installed wrapper. It verifies the application
identity before removing an installed companion app.

## Explicit wrapper registration from the CLI

The native Load action and `omlx-splash serve --model MODEL_ID
--auto-activate` verify the model and current oMLX activity before changing
`integrations.splash_path`. They back up global settings under the companion
directory and use the official lifecycle CLI. This does not edit
`model_settings.json`. Rollback restores only the previous launcher field if
oMLX is idle. A successful load leaves the wrapper registered; a failed load
restores the previous launcher path.
