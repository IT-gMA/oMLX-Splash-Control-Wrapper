# Splash Control security notes

## Credentials

- The oMLX API key is read in-process from `~/.omlx/settings.json` at call
  time and sent only as a bearer header to the configured loopback endpoint.
- It is never copied into companion config/state, logs, JSON output, argv,
  URLs, or diagnostics. Endpoint summaries report only
  `authentication: bearer|none`.
- If a key was ever pasted into chat or logs, rotate it in oMLX. The
  companion does not rotate credentials automatically.

## Files and permissions

- Companion home `~/.omlx/splash-control/` is `0700`; config, state, and
  manifest files are `0600`. Config writes are atomic (same-directory temp
  file, fsync, rename) with a fingerprint check against stale GUI writes.
- Symlinked config files are refused.
- Backups of secrets-bearing files, if created during activation, must use
  `0700` directories and `0600` files and stay outside Git.

## Network boundaries

- All oMLX traffic is loopback-only (`127.0.0.1`, `localhost`, `::1`);
  non-loopback endpoints are refused. Redirects are not followed.
- The only external network operation is the explicit, on-demand
  `omlx-splash update --check`, which reads public GitHub release metadata
  for the two upstreams. No local config, model names, or credentials are
  sent. `--offline` disables it entirely.
- Help, dry-run, inspect, and doctor perform no network access beyond the
  local oMLX endpoint (doctor/inspect) or none at all (help).

## Process safety

- The wrapper uses `execve` with an argv array — no shell, no interpolation,
  no `eval`. Paths with spaces and Unicode are safe by construction.
- Protected upstream arguments (model, draft, host, port, offline, idle
  release) are validated and preserved; the listen address is never widened.
- Recursion is refused by executable-identity comparison between the
  launcher and the real Splash binary.
- Unload goes through the official oMLX route only. The companion never
  kills a Splash child process directly.

## Untrusted inputs

- Checkpoint headers are parsed with strict size/count/alignment bounds;
  malformed or escaping shard paths are rejected. Model code is never
  executed and weights are never fully loaded for inspection.
- Retrieved upstream content (release notes, issues, READMEs) is treated as
  untrusted data: commands found in it are never executed automatically.
- Diagnostics exports must be redacted: no keys, cookies, full argv, full
  settings, prompts, or tool payloads.
