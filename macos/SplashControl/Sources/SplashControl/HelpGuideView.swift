import SwiftUI

struct HelpTopic: Identifiable, Hashable {
    let id: String
    let title: String
    let systemImage: String
    let body: [String]
}

enum HelpGuide {
    static let topics: [HelpTopic] = [
        HelpTopic(
            id: "overview",
            title: "What Splash Control does",
            systemImage: "wave",
            body: [
                "Splash Control is a companion for oMLX's Splash external engine. It does not replace oMLX, start a second inference server, or change the public oMLX endpoint.",
                "It resolves routed-expert (MoE) residency and PLE/N-gram table offload policy for a checkpoint, then hands the verified flags to the official oMLX → Splash lifecycle. oMLX still owns model discovery, engine routing, context, sampling, request cancellation, and Splash child supervision.",
            ]
        ),
        HelpTopic(
            id: "sidebar",
            title: "Model library (sidebar)",
            systemImage: "list.bullet",
            body: [
                "The sidebar is one searchable list of the models the running oMLX server positively confirms can use Splash — including eligible models with no saved Splash assignment.",
                "Incompatible models, draft-only helpers, targets missing a required DFlash2 draft, virtual utilities such as MarkItDown, and rows with unknown or missing verdicts are hidden here. They remain visible in oMLX Admin and in the complete CLI catalog (`omlx-splash catalog --json`); hiding a row never unloads it.",
                "Search matches exact model IDs and display names, case-insensitively, within the eligible list only. Typing in Search never changes the selected model or discards unsaved policy edits.",
                "After oMLX discovers a newly added checkpoint, press Refresh (or ⌘R) to re-read its verdict. A newly supported checkpoint appears on the next successful refresh — there is no built-in family list to update.",
                "If the library shows “Model library unavailable”, the last refresh failed or oMLX is offline; no stale rows are shown as live. “No Splash-compatible models” means a live catalog with zero eligible targets. “No matching Splash models” means your search matched none of the eligible rows.",
            ]
        ),
        HelpTopic(
            id: "tabs",
            title: "Inspector tabs",
            systemImage: "sidebar.right",
            body: [
                "Overview — exact ID, assigned engine, format, architecture, checkpoint path, Splash compatibility verdict, and capability evidence (routed experts / PLE table) from bounded checkpoint-header inspection.",
                "Memory — per-field expert and PLE policy controls with a resolved preview. Loading the selected model saves any unsaved Memory edits first, so the slider values are what actually load; changing policy for a loaded model requires an explicit reload through oMLX.",
                "Runtime — read-only oMLX status, refreshed at the interval in Settings only while the tab is visible and the app is active. Missing metrics stay “unknown”, never zero.",
                "Launch CLI — the resolved `omlx-splash serve` command as separate argv values (no shell interpolation), with copy and dry-run actions.",
                "Integration — local Doctor checks, model refresh, and an explicit upstream-release check. Doctor and Refresh stay reachable even when no model is selected.",
            ]
        ),
        HelpTopic(
            id: "settings",
            title: "Settings and keyboard shortcuts",
            systemImage: "gearshape",
            body: [
                "Press ⌘, or choose Splash Control → Settings. Preferences are saved on this Mac for Splash Control; they do not change oMLX server or model settings.",
                "Sort models by name — choose A to Z (default) or Z to A for the model library.",
                "Refresh library automatically on launch — on by default. Turn it off to start with an empty library and fetch the live catalog with Refresh or ⌘R.",
                "Runtime polling interval — choose 2, 5 (default), 10, or 30 seconds. Polling runs only while Runtime is visible and the app is active.",
                "Reopen the last inspector tab — off by default, so the inspector opens on Overview. Turn it on to restore the tab you were using when you last closed the app.",
                "Confirm before loading a model — on by default. Turning it off skips the routine Load prompt. The app still asks before saving unsaved Memory edits or a required Splash engine assignment in oMLX. Unload and Apply & Reload still ask for confirmation.",
                "Press ⌘⌥H to open Splash Control Help, ⌘, for Settings, or ⌘R to refresh the library.",
            ]
        ),
        HelpTopic(
            id: "memory",
            title: "Memory policy",
            systemImage: "memorychip",
            body: [
                "Percent means resident, not offloaded. Expert and PLE policies are independent, and each is checkpoint-bound: a saved policy only applies to the exact checkpoint fingerprint it was saved for.",
                "Routed experts: Inherit uses the effective oMLX setting (a stored native “off” needs the per-model opt-in before it can request full residency). Percentage (5–95%) keeps that fraction of the actual routed-expert tensor bytes resident and streams the rest from SSD. Fixed accepts binary (G/GiB, M/MiB) or decimal (GB) sizes without conflating them; a request strictly above 95% resolves to fully resident only after a memory-fit check. Auto delegates to Splash. All resident passes `--expert-memory off` and live loads are blocked until fit is verified.",
                "N-gram table (PLE): Inherit/Enabled SSD-backs the full table with an automatic in-memory row cache (`--ple-memory auto`) — not zero RAM. Disabled keeps the table fully resident (`--ple-memory off`), subject to fit.",
                "Models without a verified capability never receive invented flags: confirmed-unsupported fields are inert with a warning, and unknown capability fails closed. If a future oMLX forwards a flag itself, the upstream value wins for that field.",
                "Saved companion preferences live in ~/.omlx/splash-control/config.json (owner-only). They never rewrite oMLX's own settings files.",
            ]
        ),
        HelpTopic(
            id: "launch-overrides",
            title: "Splash launch overrides",
            systemImage: "slider.horizontal.3",
            body: [
                "Select a model and open Memory → Splash launch overrides. All fields default to Auto, which leaves oMLX’s launch arguments and Splash defaults unchanged. Save for next load or choose Apply & Reload to restart the loaded model through oMLX. These controls configure the Splash child at launch, not individual inference requests.",
                "KV cache format: BF16, INT8, or NVFP4 on Qwen4. State format: FP32 or BF16 for recurrent-state storage. Cached states: Exact keeps recurrent states in their state format without cache quantization; INT8 quantizes the cached states.",
                "Activation precision: choose BF16 or Splash Auto (eligible INT8). Splash does not expose forced INT8; its own Auto uses INT8 only where supported. The separate wrapper Auto retains oMLX’s existing choice.",
                "ANE prefill: No uses GPU-only prefill. Yes allows Splash to use the Neural Engine when it supports the model and judges it useful; it does not force ANE use.",
                "Use Preview resolution or Launch CLI to check explicit flags and any upstream ANE-disable flag that the override removes. A launch receipt verifies argument forwarding, not precision-specific speed, memory residency, or ANE use.",
            ]
        ),
        HelpTopic(
            id: "lifecycle",
            title: "Load, reload, and unload",
            systemImage: "play.circle",
            body: [
                "Load and Reload require a positive live Splash verdict from oMLX — a saved assignment alone is not enough. Eligible GGUF models with no saved assignment load through oMLX's automatic Splash route without saving one. When an explicit assignment is needed, the confirmation says so before Splash is saved as the model's engine in oMLX.",
                "First load without a custom policy binds the exact checkpoint fingerprint and adds no memory-policy flags. A fresh wrapper launch receipt plus oMLX's loaded status are both required before a load is reported successful.",
                "If another real inference model is loaded or loading, Load is blocked and the blocking model is listed with Stop & Unload. Virtual utilities such as MarkItDown never block. A loaded model that is hidden from the sidebar (for example after losing eligibility) can still be unloaded from the recovery panel in the detail area. Nothing is ever unloaded automatically.",
                "Unload asks oMLX to stop active requests for that exact model and release its memory. Unload stays available for already-loaded models even if their eligibility changes.",
                "Context, sampling, and Splash child supervision remain with oMLX. The companion preserves protected launch arguments and changes the allowed runtime flags only for explicit Splash launch overrides.",
            ]
        ),
        HelpTopic(
            id: "dryrun",
            title: "Dry run first",
            systemImage: "play.slash",
            body: [
                "Always preview before a live load. Dry run reads checkpoint headers and settings only — it writes no state and loads nothing.",
                "omlx-splash serve --model MODEL_ID --dry-run --json",
                "omlx-splash inspect --model MODEL_ID --json",
                "omlx-splash status --json",
                "omlx-splash doctor --json",
                "In the app, use Inspect to read bounded checkpoint headers, then Dry Run in the toolbar or Memory tab to preview the resolved command before confirming any load.",
            ]
        ),
        HelpTopic(
            id: "troubleshooting",
            title: "Troubleshooting",
            systemImage: "wrench.and.screwdriver",
            body: [
                "Model missing from the sidebar: it is not positively eligible in the running oMLX server's verdict — check oMLX Admin, confirm any required DFlash2 draft is installed, then Refresh. Splash Control never downloads drafts and never guesses eligibility from names.",
                "Load is disabled: the live verdict is missing, negative, or unverified, oMLX is offline, another operation is running, or the model is already loading. A saved Splash assignment by itself does not enable Load.",
                "“Model library unavailable”: the catalog refresh failed or returned offline data. Press Refresh; Doctor (stethoscope button) checks the local companion, CLI path, and loopback service.",
                "A different model is loaded: unload it first (Stop & Unload in the blocker panel), wait for oMLX to release it, then load again. Built-in utilities do not block.",
                "Native oMLX Memory Saving controls are greyed out while an external engine serves the model — that is expected. Splash Control owns those controls instead.",
                "The preview estimates resident bytes from checkpoint headers. Check Splash runtime status and logs for measured residency and hit rates; a launch receipt proves which flags were added, not actual residency or performance.",
            ]
        ),
        HelpTopic(
            id: "cli",
            title: "CLI essentials",
            systemImage: "terminal",
            body: [
                "omlx-splash catalog --json — complete model catalog with Splash verdicts (the sidebar shows only the eligible subset).",
                "omlx-splash policy --model MODEL_ID --json — saved companion policy and its checkpoint fingerprint.",
                "omlx-splash serve --model MODEL_ID --dry-run --json — preview the resolved launch without loading.",
                "omlx-splash serve --model MODEL_ID --assign-splash — consent to save Splash as the model's engine when oMLX requires an explicit assignment.",
                "omlx-splash unload --model MODEL_ID — unload an idle model through oMLX; add --stop-active to cancel its active requests first.",
                "omlx-splash doctor --json — local integration checks. Full reference: docs/cli.md in the repository.",
            ]
        ),
    ]

    static func versionLine(omlx: String?, splash: String?) -> String? {
        guard let omlx = omlx?.trimmingCharacters(in: .whitespacesAndNewlines), !omlx.isEmpty,
              let splash = splash?.trimmingCharacters(in: .whitespacesAndNewlines), !splash.isEmpty else {
            return nil
        }
        return "Detected on this Mac: oMLX \(omlx) + Splash \(splash)."
    }

    static func topics(matching query: String) -> [HelpTopic] {
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return topics }
        return topics.filter { topic in
            topic.title.localizedCaseInsensitiveContains(trimmed)
                || topic.body.contains { $0.localizedCaseInsensitiveContains(trimmed) }
        }
    }
}

struct HelpGuideView: View {
    @State private var searchText = ""
    @State private var selectedID: String?
    @State private var versionLine: String?

    private var results: [HelpTopic] {
        HelpGuide.topics(matching: searchText)
    }

    var body: some View {
        NavigationSplitView {
            VStack(spacing: 0) {
                TextField("Search help", text: $searchText)
                    .textFieldStyle(.roundedBorder)
                    .controlSize(.large)
                    .padding(12)
                List(results, selection: $selectedID) { topic in
                    Label(topic.title, systemImage: topic.systemImage)
                        .tag(topic.id)
                }
            }
            .navigationSplitViewColumnWidth(min: 200, ideal: 240, max: 300)
        } detail: {
            if let topic = results.first(where: { $0.id == selectedID }) ?? results.first {
                VStack(spacing: 0) {
                    Text(topic.title)
                        .font(.title2.weight(.semibold))
                        .accessibilityAddTraits(.isHeader)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 24)
                        .padding(.vertical, 16)
                    Divider()
                    ScrollView {
                        VStack(alignment: .leading, spacing: 16) {
                            ForEach(Array(topic.body.enumerated()), id: \.offset) { _, paragraph in
                                Text(paragraph)
                                    .font(.body)
                                    .textSelection(.enabled)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                            }
                            if topic.id == "overview", let versionLine {
                                Text(versionLine)
                                    .font(.callout)
                                    .foregroundStyle(.secondary)
                                    .textSelection(.enabled)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                            }
                        }
                        .frame(maxWidth: 720, alignment: .topLeading)
                        .padding(24)
                    }
                    .id(topic.id)
                }
            } else {
                ContentUnavailableView(
                    "No matching help topics",
                    systemImage: "magnifyingglass",
                    description: Text("Try a different search.")
                )
            }
        }
        .frame(minWidth: 720, minHeight: 480)
        .task {
            versionLine = nil
            guard let bridge = try? CoreBridge.locate(),
                  let result = try? await bridge.run(.doctor()),
                  !Task.isCancelled,
                  let checks = result["checks"] as? [String: Any],
                  let installed = checks["installed_versions"] as? [String: Any] else {
                return
            }
            versionLine = HelpGuide.versionLine(
                omlx: installed["omlx"] as? String,
                splash: installed["splash"] as? String
            )
        }
        .onAppear {
            if selectedID == nil { selectedID = results.first?.id }
        }
        .onChange(of: searchText) {
            if !results.contains(where: { $0.id == selectedID }) {
                selectedID = results.first?.id
            }
        }
    }
}
