import AppKit
import SwiftUI

enum HelpBlock: Hashable {
    case lead(String)
    case heading(String)
    case paragraph(String)
    case list([String])
    case code(String)
    case note(String)

    var searchableText: [String] {
        switch self {
        case .lead(let text), .heading(let text), .paragraph(let text), .code(let text), .note(let text):
            return [text]
        case .list(let items):
            return items
        }
    }
}

struct HelpTopic: Identifiable, Hashable {
    let id: String
    let title: String
    let systemImage: String
    let blocks: [HelpBlock]

    var body: [String] {
        blocks.flatMap(\.searchableText)
    }
}

enum HelpGuide {
    static let topics: [HelpTopic] = [
        HelpTopic(
            id: "overview",
            title: "What Splash Control does",
            systemImage: "wave",
            blocks: [
                .lead("Splash Control is a companion for oMLX's Splash external engine. It does not replace oMLX, start a second inference server, or change the public oMLX endpoint."),
                .heading("Ownership"),
                .paragraph("It resolves routed-expert (MoE) residency and PLE/N-gram table offload policy for a checkpoint, then hands the verified flags to the official oMLX → Splash lifecycle. oMLX still owns model discovery, engine routing, context, sampling, request cancellation, and Splash child supervision."),
            ]
        ),
        HelpTopic(
            id: "sidebar",
            title: "Model library (sidebar)",
            systemImage: "list.bullet",
            blocks: [
                .lead("The sidebar is one searchable list of the models the running oMLX server positively confirms can use Splash — including eligible models with no saved Splash assignment."),
                .heading("Visible models"),
                .paragraph("Incompatible models, draft-only helpers, targets missing a required DFlash2 draft, virtual utilities such as MarkItDown, and rows with unknown or missing verdicts are hidden here. They remain visible in oMLX Admin and in the complete CLI catalog (`omlx-splash catalog --json`); hiding a row never unloads it."),
                .paragraph("Search matches exact model IDs and display names, case-insensitively, within the eligible list only. Typing in Search never changes the selected model or discards unsaved policy edits."),
                .heading("Refresh and empty states"),
                .paragraph("After oMLX discovers a newly added checkpoint, press Refresh (or ⌘R) to re-read its verdict. A newly supported checkpoint appears on the next successful refresh — there is no built-in family list to update."),
                .paragraph("If the library shows “Model library unavailable”, the last refresh failed or oMLX is offline; no stale rows are shown as live. “No Splash-compatible models” means a live catalog with zero eligible targets. “No matching Splash models” means your search matched none of the eligible rows."),
            ]
        ),
        HelpTopic(
            id: "tabs",
            title: "Inspector tabs",
            systemImage: "sidebar.right",
            blocks: [
                .lead("Each inspector tab keeps a different kind of evidence close to the selected checkpoint."),
                .list([
                    "Overview — exact ID, assigned engine, format, architecture, checkpoint path, Splash compatibility verdict, and capability evidence (routed experts / PLE table) from bounded checkpoint-header inspection. The copy icon copies the exact oMLX ID; the folder icon opens the saved model folder. A qualified model header opens its Hugging Face repository in the default browser.",
                    "Memory — per-field expert and PLE policy controls with a resolved preview. Loading the selected model saves any unsaved Memory edits first, so the controls are what actually load; changing policy for a loaded model requires an explicit reload through oMLX.",
                    "Runtime — read-only oMLX status, refreshed at the interval in Settings only while the tab is visible and the app is active. Missing metrics stay “unknown”, never zero.",
                    "Launch CLI — the resolved `omlx-splash serve` command as separate argv values (no shell interpolation), with copy and dry-run actions.",
                    "Integration — local Doctor checks, model refresh, and an explicit upstream-release check. Doctor and Refresh stay reachable even when no model is selected.",
                ]),
            ]
        ),
        HelpTopic(
            id: "settings",
            title: "Settings and keyboard shortcuts",
            systemImage: "gearshape",
            blocks: [
                .lead("Press ⌘, or choose Splash Control → Settings. Preferences are saved on this Mac for Splash Control; they do not change oMLX server or model settings."),
                .heading("General"),
                .list([
                    "Sort models by name — choose A to Z (default) or Z to A for the model library.",
                    "Refresh library automatically on launch — on by default. Turn it off to start with an empty library and fetch the live catalog with Refresh or ⌘R.",
                    "Runtime polling interval — choose 2, 5 (default), 10, or 30 seconds. Polling runs only while Runtime is visible and the app is active.",
                    "Reopen the last inspector tab — off by default, so the inspector opens on Overview. Turn it on to restore the tab you were using when you last closed the app.",
                    "Confirm before loading a model — on by default. Turning it off skips the routine Load prompt. The app still asks before saving unsaved Memory edits or a required Splash engine assignment in oMLX. Unload and Apply & Reload still ask for confirmation.",
                ]),
                .heading("Shortcuts"),
                .paragraph("Press ⌘S to hide or show the Main model sidebar, ⌘⌥H to open Splash Control Help, ⌘, for Settings, or ⌘R to refresh the library."),
            ]
        ),
        HelpTopic(
            id: "memory",
            title: "Memory policy",
            systemImage: "memorychip",
            blocks: [
                .lead("Percent means resident, not offloaded. Expert and PLE policies are independent, and each is checkpoint-bound: a saved policy only applies to the exact checkpoint fingerprint it was saved for."),
                .heading("Routed experts"),
                .paragraph("Inherit uses the effective oMLX setting; a stored native “off” needs the per-model opt-in before it can request full residency. Percentage (5–95%) keeps that fraction of the actual routed-expert tensor bytes resident and streams the rest from SSD."),
                .paragraph("Fixed accepts binary (G/GiB, M/MiB) or decimal (GB) sizes without conflating them. A request strictly above 95% resolves to fully resident only after a memory-fit check. Auto delegates to Splash. All resident passes `--expert-memory off`, and live loads remain blocked until fit is verified."),
                .heading("N-gram table (PLE)"),
                .paragraph("Inherit and Enabled SSD-back the full table with an automatic in-memory row cache (`--ple-memory auto`) — not zero RAM. Disabled keeps the table fully resident (`--ple-memory off`), subject to fit."),
                .heading("Support and saved preferences"),
                .note("Models without a verified capability never receive invented flags. Confirmed-unsupported fields are inert with a warning, while unknown capability fails closed. If oMLX forwards a flag itself, the upstream value wins."),
                .paragraph("Saved companion preferences live in `~/.omlx/splash-control/config.json` (owner-only). They never rewrite oMLX's own settings files."),
            ]
        ),
        HelpTopic(
            id: "launch-overrides",
            title: "Splash launch overrides",
            systemImage: "slider.horizontal.3",
            blocks: [
                .lead("Select a model and open Memory → Splash launch overrides. All fields default to Auto, which leaves oMLX’s launch arguments and Splash defaults unchanged."),
                .paragraph("Save for next load or choose Apply & Reload to restart the loaded model through oMLX. These controls configure the Splash child at launch, not individual inference requests."),
                .list([
                    "KV cache format — BF16, INT8, or NVFP4 on verified Qwen4 checkpoints. State format — FP32 or BF16 for recurrent-state storage. Cached states — Exact keeps recurrent states in their state format; INT8 quantizes them.",
                    "Activation precision — choose BF16 or Splash Auto (eligible INT8). Splash does not expose forced INT8. The separate wrapper Auto retains oMLX’s existing choice.",
                    "ANE prefill — No uses GPU-only prefill. Yes permits Splash to use the Neural Engine when it supports the model and judges it useful; it does not force ANE use.",
                ]),
                .note("Use Preview resolution or Launch CLI to inspect explicit flags and any upstream ANE-disable flag that an override removes. A launch receipt verifies argument forwarding, not precision-specific speed, memory residency, or ANE use."),
            ]
        ),
        HelpTopic(
            id: "lifecycle",
            title: "Load, reload, and unload",
            systemImage: "play.circle",
            blocks: [
                .lead("Load and Reload require a positive live Splash verdict from oMLX — a saved assignment alone is not enough."),
                .list([
                    "Eligible GGUF models with no saved assignment load through oMLX's automatic Splash route without saving one. When an explicit assignment is needed, the confirmation says so before Splash is saved as the model's engine in oMLX.",
                    "A first load without a custom policy binds the exact checkpoint fingerprint and adds no memory-policy flags. A fresh wrapper launch receipt plus oMLX's loaded status are required before a load is reported successful.",
                    "If another real inference model is loaded or loading, Load is blocked and the blocking model is listed with Stop & Unload. Virtual utilities such as MarkItDown never block. A loaded model hidden from the sidebar can still be unloaded from the detail recovery panel. Nothing is ever unloaded automatically.",
                    "Unload asks oMLX to stop active requests for that exact model and release its memory. It stays available for an already-loaded model even if that model later loses eligibility.",
                ]),
                .note("Context, sampling, and Splash child supervision remain with oMLX. The companion preserves protected launch arguments and changes only the explicitly supported launch fields."),
            ]
        ),
        HelpTopic(
            id: "dryrun",
            title: "Dry run first",
            systemImage: "play.slash",
            blocks: [
                .lead("Always preview before a live load. Dry run reads checkpoint headers and settings only — it writes no state and loads nothing."),
                .code("""
omlx-splash serve --model MODEL_ID --dry-run --json
omlx-splash inspect --model MODEL_ID --json
omlx-splash status --json
omlx-splash doctor --json
"""),
                .paragraph("In the app, use Inspect to read bounded checkpoint headers, then Dry Run in the toolbar or Memory tab to preview the resolved command before confirming any load."),
            ]
        ),
        HelpTopic(
            id: "troubleshooting",
            title: "Troubleshooting",
            systemImage: "wrench.and.screwdriver",
            blocks: [
                .lead("Start with the visible state and the exact model ID; Splash Control does not infer eligibility or runtime success from names."),
                .list([
                    "Model missing from the sidebar — it is not positively eligible in the running oMLX verdict. Check oMLX Admin, confirm any required DFlash2 draft is installed, then Refresh. Splash Control never downloads drafts or guesses eligibility from names.",
                    "Load is disabled — the live verdict is missing, negative, or unverified; oMLX is offline; another operation is running; or the model is loading. A saved Splash assignment by itself does not enable Load.",
                    "“Model library unavailable” — the catalog refresh failed or returned offline data. Press Refresh; Doctor checks the local companion, CLI path, and loopback service.",
                    "A different model is loaded — unload it first with Stop & Unload in the blocker panel, wait for oMLX to release it, then load again. Built-in utilities do not block.",
                    "Native oMLX Memory Saving controls are greyed out while an external engine serves the model — that is expected. Splash Control owns those controls instead.",
                    "Resident-byte preview is estimated from checkpoint headers. Check Splash runtime status and logs for measured residency and hit rates; a launch receipt proves forwarded flags, not residency or performance.",
                ]),
            ]
        ),
        HelpTopic(
            id: "cli",
            title: "CLI essentials",
            systemImage: "terminal",
            blocks: [
                .lead("The canonical CLI uses the same policy resolver as the native app and remains usable when the optional dispatcher is not active."),
                .code("""
omlx-splash catalog --json
omlx-splash policy --model MODEL_ID --json
omlx-splash serve --model MODEL_ID --dry-run --json
omlx-splash serve --model MODEL_ID --assign-splash
omlx-splash unload --model MODEL_ID
omlx-splash doctor --json
"""),
                .list([
                    "`catalog --json` shows the complete model catalog with Splash verdicts; the sidebar shows only the eligible subset.",
                    "`policy` shows the saved companion policy and exact checkpoint fingerprint.",
                    "`serve --dry-run` previews the resolved launch without loading. `--assign-splash` explicitly saves Splash as the engine only when oMLX requires an assignment.",
                    "`unload` targets an idle model through oMLX. Add `--stop-active` to cancel active requests first.",
                    "`doctor --json` performs local integration checks. Full reference: `docs/cli.md` in the repository.",
                ]),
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
                || topic.blocks.contains { block in
                    block.searchableText.contains { text in
                        text.localizedCaseInsensitiveContains(trimmed)
                    }
                }
        }
    }
}

struct HelpGuideView: View {
    @State private var searchText = ""
    @State private var selectedID: String?
    @State private var versionLine: String?
    let detectInstalledVersions: Bool

    init(initialTopicID: String? = nil, detectInstalledVersions: Bool = true) {
        _selectedID = State(initialValue: initialTopicID)
        self.detectInstalledVersions = detectInstalledVersions
    }

    private var results: [HelpTopic] {
        HelpGuide.topics(matching: searchText)
    }

    var body: some View {
        NavigationSplitView {
            VStack(spacing: 0) {
                HStack(spacing: 7) {
                    Image(systemName: "magnifyingglass")
                        .foregroundStyle(.secondary)
                    TextField("Search Help", text: $searchText)
                        .textFieldStyle(.plain)
                        .accessibilityLabel("Search Help")
                    if !searchText.isEmpty {
                        Button {
                            searchText = ""
                        } label: {
                            Image(systemName: "xmark.circle.fill")
                        }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Clear Help search")
                        .help("Clear search")
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .background(.quaternary, in: RoundedRectangle(cornerRadius: 7))
                .padding(12)
                List(results, selection: $selectedID) { topic in
                    let selected = selectedID == topic.id
                    let foreground = selected ? Color.white : Color(nsColor: .labelColor)
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Image(systemName: topic.systemImage)
                            .frame(width: 18)
                            .foregroundStyle(foreground)
                        Text(topic.title)
                            .foregroundStyle(foreground)
                            .lineLimit(2)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                        .lineLimit(2)
                        .accessibilityLabel(topic.title)
                        .tag(topic.id)
                }
                .listStyle(.sidebar)
            }
            .navigationSplitViewColumnWidth(min: 200, ideal: 240, max: 300)
        } detail: {
            if let topic = results.first(where: { $0.id == selectedID }) ?? results.first {
                VStack(spacing: 0) {
                    Label(topic.title, systemImage: topic.systemImage)
                        .font(.title2.weight(.semibold))
                        .labelStyle(.titleAndIcon)
                        .accessibilityAddTraits(.isHeader)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 24)
                        .padding(.vertical, 16)
                    Divider()
                    ScrollView {
                        HelpArticle(
                            blocks: articleBlocks(for: topic)
                        )
                        .frame(maxWidth: 760, alignment: .topLeading)
                        .padding(SplashVisual.contentInset + 4)
                    }
                    .id(topic.id)
                }
            } else {
                VStack(spacing: 12) {
                    Spacer()
                    Image(systemName: "magnifyingglass")
                        .font(.title)
                        .foregroundStyle(.secondary)
                    Text("No matching help topics")
                        .font(.title3.weight(.semibold))
                    Text("Try a different term or clear the search.")
                        .foregroundStyle(.secondary)
                    Button("Clear Search") {
                        searchText = ""
                    }
                    .keyboardShortcut(.cancelAction)
                    Spacer()
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .frame(minWidth: 720, minHeight: 480)
        .task {
            guard detectInstalledVersions else { return }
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

    private func articleBlocks(for topic: HelpTopic) -> [HelpBlock] {
        guard topic.id == "overview", let versionLine else { return topic.blocks }
        return topic.blocks + [.note(versionLine)]
    }

    private struct HelpArticle: View {
        let blocks: [HelpBlock]

        var body: some View {
            VStack(alignment: .leading, spacing: 16) {
                ForEach(Array(blocks.enumerated()), id: \.offset) { _, block in
                    content(for: block)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }

        @ViewBuilder
        private func content(for block: HelpBlock) -> some View {
            switch block {
            case .lead(let text):
                HelpGuideView.helpText(text, style: .body, weight: .medium)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            case .heading(let text):
                Text(text)
                    .font(.title3.weight(.semibold))
                    .accessibilityAddTraits(.isHeader)
                    .padding(.top, 4)
            case .paragraph(let text):
                HelpGuideView.helpText(text)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            case .list(let items):
                VStack(alignment: .leading, spacing: 10) {
                    ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                        HStack(alignment: .top, spacing: 8) {
                            Circle()
                                .fill(Color.secondary)
                                .frame(width: 4, height: 4)
                                .padding(.top, 7)
                            HelpGuideView.helpText(item)
                                .textSelection(.enabled)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
            case .code(let text):
                MonospacedTextBlock(text: text)
                    .accessibilityLabel("Command example")
            case .note(let text):
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: "info.circle.fill")
                        .foregroundStyle(Color.accentColor)
                        .accessibilityHidden(true)
                    HelpGuideView.helpText(text)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(Color.accentColor.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
                .accessibilityElement(children: .combine)
            }
        }
    }

    private static func helpText(
        _ value: String,
        style: Font.TextStyle = .body,
        weight: Font.Weight = .regular
    ) -> Text {
        value.split(separator: "`", omittingEmptySubsequences: false)
            .enumerated()
            .reduce(Text("")) { result, entry in
                let text = Text(entry.element)
                    .font(.system(
                        style,
                        design: entry.offset.isMultiple(of: 2) ? .default : .monospaced,
                        weight: entry.offset.isMultiple(of: 2) ? weight : .regular
                    ))
                return result + text
            }
    }
}
