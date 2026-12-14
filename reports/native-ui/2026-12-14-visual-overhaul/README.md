# Splash Control visual overhaul — fixture evidence

Date: 14 December 2026

## Scope and boundary

This is source-only, fixture-backed evidence for the Main, Settings, and Help
visual pass. The staged source was rendered with synthetic model, policy,
runtime-override, and help content. No installed app was replaced and no live
oMLX settings, model lifecycle, endpoint, authentication, upstream binary, Git
commit, or push activity was used.

The baseline is repository `908501f5ef25bb2ff542f9e0ff87359c53fbb402`. A
temporary archived copy received only test-host switches to suppress bridge,
connection, and installed-version tasks; no baseline visual behavior was
changed. Current evidence was rendered from the updated worktree.

## Fixture renders

| Surface | Baseline | Current |
| --- | --- | --- |
| Main → Memory, 980×640, light | ![Baseline Main minimum](screenshots/baseline/main-memory-minimum-light.png) | ![Current Main minimum](screenshots/current/main-memory-minimum-light.png) |
| Main → Memory, 1320×800, dark | ![Baseline Main wide dark](screenshots/baseline/main-memory-wide-dark.png) | ![Current Main wide dark](screenshots/current/main-memory-wide-dark.png) |
| Main → Memory actions, 980×640 after scroll, light | — | ![Current Main actions](screenshots/current/main-memory-actions-minimum-light.png) |
| Settings → General, 540×440, light | ![Baseline General](screenshots/baseline/settings-general-light.png) | ![Current General](screenshots/current/settings-general-light.png) |
| Settings → General footer, 540×440 after scroll, light | — | ![Current General footer](screenshots/current/settings-general-footer-light.png) |
| Settings → Connection, 540×440, dark | ![Baseline Connection](screenshots/baseline/settings-connection-dark.png) | ![Current Connection](screenshots/current/settings-connection-dark.png) |
| Help → Memory policy, 720×480, light | ![Baseline Help minimum](screenshots/baseline/help-memory-minimum-light.png) | ![Current Help minimum](screenshots/current/help-memory-minimum-light.png) |
| Help → Memory policy, 900×600, dark | ![Baseline Help wide dark](screenshots/baseline/help-memory-wide-dark.png) | ![Current Help wide dark](screenshots/current/help-memory-wide-dark.png) |

## Reviewed outcomes

- **Main:** long variant names and exact identities remain inspectable; the
  selected sidebar row is readable; controls use aligned label/value rows;
  the redundant percentage progress bar is removed; and Memory separates
  editable policy, resolved evidence, and the action area. A single feedback
  notice remains outside the scrolling inspector.
- **Settings:** both tabs use native grouped-form alignment at the existing
  scene size. Gateway status and read-only diagnostics are separate from
  override mutations. IPv6-shaped values remain bounded and selectable.
- **Help:** topics are rendered from typed content blocks, body text still
  participates in search, inline flags render as monospace rather than visible
  Markdown punctuation, command examples are selectable code blocks, and
  Memory policy has explicit routed-expert, PLE, and support sections.

The current dark samples render readable selected and unselected rows, headers,
controls, helper text, warnings, and Help article content on semantic dark
window backgrounds. The minimum-height scroll captures reach Preview, Save for
next load, Reset companion override, Apply & Reload, and the General Settings
Help footer without resizing the scenes.

## Verification

```sh
(cd macos/SplashControl && swift test)
(cd macos/SplashControl && SPLASH_CONTROL_SNAPSHOT_DIR=/tmp/splash-control-snapshots swift test --filter VisualSnapshotTests)
git diff --check
```

The snapshot environment variable is test-only. It writes to the supplied
directory; normal app startup creates no demo mode and ignores it.

The final Swift run passed all 32 tests in five suites. The updated staged
`.build/package/Splash-Control.app` passed plist lint and strict ad hoc
signature verification. At that fixture-verification checkpoint, the installed
app remained unchanged; the separately authorized replacement followed later.

## Separate live installation evidence

After explicit follow-up authorization on 14 December 2026, the running
Splash Control process was closed and only
`/Applications/Splash Control.app` was replaced from the verified staged
bundle. The installer was intentionally not run for this upgrade because its
documented first-install path would also rewrite companion config/payload and
refuses an existing install.

The previous installed app was retained at:

```text
~/.omlx/splash-control/backups/visual-overhaul-live-20261214-1015/Splash Control.app
```

Staged and installed executables both match:

```text
d9c0f417ae09647dda50cf08c7a0c9bcc913726490f0ee093ca635e234d5bc7c
```

The live and rollback app bundles passed strict ad hoc signature verification;
the live plist passed `plutil -lint`.

Read-only native AX checks then confirmed the updated:

- Main Memory headings, requested/effective evidence, and action grouping.
- General Settings grouped form.
- Connection status groups and aligned Host/Port fields, with the detected
  and effective address matching and reachable.
- Help split view, topic symbols, and structured Memory policy article with
  routed-expert, PLE, and support headings.

The Main window was left running. Temporary Settings and Help windows were
closed. No Load, Dry Run, Save, Reset, Reload, Unload, endpoint override,
oMLX settings edit, model lifecycle, upstream operation, Git commit, or push
was performed.

## Follow-up: Command-S sidebar toggle

The follow-up build adds one View-menu command:
`⌘S` toggles Main's left sidebar and shares the exact visibility binding used
by the native sidebar toolbar control.

Verification:

- All 33 Swift tests in five suites passed, including a direct toggle-state
  regression test.
- The updated staged bundle passed plist lint and strict signature
  verification with executable SHA-256
  `50de2250f335bef5dbd5e15177aa3b2e2ade85f7d77f8f64804a23cb7cc00180`.
- The current live `/Applications` executable matches that hash and passes
  strict signature verification.
- Live AX observation after the first `⌘S` showed the 255 pt sidebar removed
  and the toolbar action changed to Show Sidebar. The second `⌘S` restored
  the sidebar and changed the action to Hide Sidebar. It was left visible.

The immediately previous live app is retained at:

```text
~/.omlx/splash-control/backups/cmd-s-sidebar-live-20261214-1026/Splash Control.app
```

This follow-up did not load, unload, save, dry-run, reload, or otherwise
mutate model or oMLX integration state.

## Not verified

- Interactive Tab/Shift-Tab traversal, actual VoiceOver traversal/name/value,
  collapsed-sidebar restoration, increased contrast, reduced motion, and
  reduced transparency were not exercised by the offscreen fixture renderer.
- Live app-window geometry, menu presentation, installed-bundle behavior, and
  native live endpoint/model states were not exercised. These remain separate
  from this fixture pass.

No live evidence is claimed.
