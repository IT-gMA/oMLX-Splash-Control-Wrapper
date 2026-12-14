import Foundation
import Testing
@testable import SplashControl

struct CoreBridgeTests {
    @Test
    func copiedArgumentsQuoteMetacharactersAndApostrophes() {
        #expect(CoreBridge.shellWord("Exact O'Model $(x)") == "'Exact O'\\''Model $(x)'")
        #expect(CoreBridge.shellWord("") == "''")
    }

    @Test
    func dryRunKeepsValuesAsArguments() {
        let command = CoreCommand.dryRun(
            model: "Exact Model With Spaces",
            expert: "70%",
            ple: "on"
        )

        #expect(command.arguments == [
            "serve",
            "--model",
            "Exact Model With Spaces",
            "--dry-run",
            "--json",
            "--moe-ssd-offload",
            "70%",
            "--ple-ssd-offload",
        ])
    }

    @Test
    func runtimeOverridesOmitUntouchedAutoAndExplicitlyClearPreviousChoices() {
        let saved = SplashRuntimeOverrides(["kv_format": "nvfp4", "ane_prefill": "no"])
        var draft = SplashRuntimeOverrides()
        #expect(draft.arguments().isEmpty)
        #expect(draft[.stateFormat] == "auto")
        draft[.activations] = "engine-auto"
        draft[.anePrefill] = "yes"
        let command = CoreCommand.dryRun(
            model: "Exact Qwen4",
            expert: nil,
            ple: nil,
            runtimeArguments: draft.arguments(replacing: saved)
        )
        #expect(Array(command.arguments.suffix(6)) == [
            "--kv-format", "auto", "--activations", "engine-auto", "--ane-prefill", "yes",
        ])
        #expect(!SplashRuntimeOverrides.Field.activations.choices.contains("int8"))
    }

    @Test
    func loadAutoActivatesWithoutOwningContext() {
        #expect(CoreCommand.load(model: "Exact Model").arguments == [
            "serve",
            "--model",
            "Exact Model",
            "--auto-activate",
            "--json",
        ])
        #expect(!CoreCommand.load(model: "Exact Model").arguments.contains("--max-context-window"))
        #expect(CoreCommand.load(model: "Exact Model", reload: true).arguments.last == "--reload")
        #expect(!CoreCommand.load(model: "Exact Model", reload: true).arguments.contains("--assign-splash"))
        #expect(CoreCommand.load(model: "Exact Model", assignSplash: true).arguments.last == "--assign-splash")
    }

    @Test
    func helpGuideCoversCoreTopicsAndSearchesCaseInsensitively() {
        let ids = HelpGuide.topics.map(\.id)
        #expect(ids.contains("sidebar"))
        #expect(ids.contains("memory"))
        #expect(ids.contains("lifecycle"))
        #expect(ids.contains("troubleshooting"))
        #expect(Set(ids).count == ids.count)
        #expect(HelpGuide.topics.allSatisfy { !$0.title.isEmpty && !$0.body.isEmpty })

        #expect(HelpGuide.topics(matching: "").count == HelpGuide.topics.count)
        #expect(HelpGuide.topics(matching: "DRAFT").map(\.id).contains("sidebar"))
        #expect(HelpGuide.topics(matching: "unload").map(\.id).contains("lifecycle"))
        #expect(HelpGuide.topics(matching: "no-such-topic-xyz").isEmpty)
    }

    @Test
    func helpGuideSearchesItsTypedContentWithoutASecondTextSource() throws {
        let dryRun = try #require(HelpGuide.topics.first { $0.id == "dryrun" })
        let commands = dryRun.blocks.compactMap { block -> String? in
            if case .code(let text) = block { return text }
            return nil
        }
        #expect(commands.count == 1)
        #expect(commands[0].components(separatedBy: "\n").count == 4)
        #expect(commands[0].contains("omlx-splash serve --model MODEL_ID --dry-run --json"))

        let memory = try #require(HelpGuide.topics.first { $0.id == "memory" })
        #expect(memory.blocks.contains { block in
            if case .heading("Routed experts") = block { return true }
            return false
        })
        #expect(memory.body == memory.blocks.flatMap(\.searchableText))
        #expect(HelpGuide.topics(matching: "~/.omlx/splash-control/config.json").map(\.id) == ["memory"])
        #expect(HelpGuide.topics(matching: "omlx-splash catalog --json").map(\.id).contains("cli"))
    }

    @Test
    func helpGuideShowsOnlyTheTwoDetectedVersions() {
        #expect(HelpGuide.versionLine(omlx: " 0.9.1rc2 ", splash: "2.1.3")
            == "Detected on this Mac: oMLX 0.9.1rc2 + Splash 2.1.3.")
        #expect(HelpGuide.versionLine(omlx: nil, splash: "2.1.3") == nil)
        #expect(HelpGuide.versionLine(omlx: "0.9.1rc2", splash: nil) == nil)
        #expect(HelpGuide.versionLine(omlx: "0.9.1rc2", splash: " \n ") == nil)
    }

    @MainActor
    @Test
    func doctorShowsLocalChecksOfflineAndReplacesStaleResultsOnFailure() async throws {
        let files = FileManager.default
        let directory = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: directory) }
        let executable = directory.appendingPathComponent("doctor-fixture")
        let dashboard = DashboardModel(bridge: CoreBridge(executableURL: executable))

        try """
        #!/bin/sh
        [ "$#" -eq 2 ] && [ "$1" = doctor ] && [ "$2" = --json ] || exit 64
        printf '%s\n' '{"schema_version":1,"checks":{"omlx":{"state":"offline"}}}'
        """.write(to: executable, atomically: false, encoding: .utf8)
        try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: executable.path)
        await dashboard.runDoctor()
        #expect(dashboard.showingDoctor)
        #expect(!dashboard.doctorRunning)
        #expect(dashboard.offline)
        #expect(dashboard.doctorError == nil)
        let checks = dashboard.doctorObject["checks"] as? [String: [String: String]]
        #expect(checks?["omlx"]?["state"] == "offline")

        try """
        #!/bin/sh
        printf '%s\n' '{"schema_version":1,"checks":[]}'
        """.write(to: executable, atomically: false, encoding: .utf8)
        await dashboard.runDoctor()
        #expect(!dashboard.doctorRunning)
        #expect(dashboard.doctorObject.isEmpty)
        #expect(dashboard.doctorError == BridgeError.invalidJSON.localizedDescription)
        #expect(dashboard.errorMessage == nil)
    }

    @Test
    func unloadPreservesExactModelIDAndUsesOfficialLifecycleCommand() {
        #expect(CoreCommand.unload(model: "Native / Model").arguments
            == ["unload", "--model", "Native / Model", "--stop-active", "--json"])
    }

    @Test
    func v5LifecycleProgressStaysScopedToTheSelectedAction() {
        let loading = LifecycleOperation.loading("Exact Model")
        let unloading = LifecycleOperation.unloading("Exact Model")

        #expect(loading.isActive(for: "Exact Model"))
        #expect(unloading.isActive(for: "Exact Model"))
        #expect(!loading.isActive(for: "Other Model"))
        #expect(!unloading.isActive(for: "Other Model"))
    }

    @Test
    func parsesExactModelRows() throws {
        let model = try #require(ModelSummary.parse([
            "id": "Exact Model",
            "display_name": "Display",
            "model_path": "/models/exact",
            "model_format": "safetensors",
            "config_model_type": "qwen4_moe_text",
            "loaded": true,
            "settings": ["external_engine": "splash", "max_context_window": 449_536],
        ]))

        #expect(model.id == "Exact Model")
        #expect(model.isSplash)
        #expect(model.loaded)
        #expect(model.splashEligibility == nil)
    }

    @Test
    func parsesDiscoveredEligibilityWithoutChangingEngineAssignment() throws {
        for state in ["eligible", "draft_required", "ineligible", "unknown", "helper", "new_upstream_state"] {
            let model = try #require(ModelSummary.parse([
                "id": "Future Model",
                "splash_eligibility": [
                    "state": state,
                    "reason": "oMLX evidence.",
                    "draft_repo": "org/exact-draft",
                ],
            ]))
            #expect(model.engine == nil)
            #expect(!model.isSplash)
            #expect(model.isSplashEligible == (state == "eligible"))
            #expect(model.splashEligibility?.reason == "oMLX evidence.")
            #expect(model.splashEligibility?.draftRepo == "org/exact-draft")
        }

        let assignedWithoutDraft = try #require(ModelSummary.parse([
            "id": "Assigned Model",
            "settings": ["external_engine": "splash"],
            "splash_eligibility": ["state": "draft_required", "reason": "Draft missing."],
        ]))
        #expect(assignedWithoutDraft.isSplash)
        #expect(!assignedWithoutDraft.isSplashEligible)
    }

    private func fixture(_ id: String, state: String? = nil, engine: String? = nil,
                         loaded: Bool = false, virtual: Bool = false) throws -> ModelSummary {
        var row: [String: Any] = [
            "id": id,
            "display_name": id,
            "model_format": "safetensors",
            "loaded": loaded,
            "virtual": virtual,
        ]
        if let engine { row["settings"] = ["external_engine": engine] }
        if let state { row["splash_eligibility"] = ["state": state, "reason": "oMLX evidence."] }
        return try #require(ModelSummary.parse(row))
    }

    @MainActor
    @Test
    func unsavedExpertEditsAreDetectedAndDisclosedBeforeLoad() throws {
        let dashboard = DashboardModel()
        let target = try fixture("acme/MoE-35B", state: "eligible", engine: "splash")
        dashboard.applyCatalog(source: "omlx_discovery", rows: [target])
        dashboard.selectedID = target.id
        dashboard.expertMode = "Percentage"
        dashboard.expertPercent = 70
        dashboard.savedExpertArgument = "70%"

        #expect(!dashboard.hasUnsavedPolicyEdits)
        #expect(!dashboard.loadConfirmationMessage(for: target).contains("saved for this model first"))

        dashboard.expertPercent = 45
        #expect(dashboard.hasUnsavedPolicyEdits)
        #expect(dashboard.loadConfirmationMessage(for: target).contains("saved for this model first"))

        dashboard.expertMode = "Fixed"
        dashboard.fixedMemory = "8G"
        #expect(dashboard.expertArgument == "8G")
        #expect(dashboard.hasUnsavedPolicyEdits)

        let other = try fixture("acme/Other-MoE", state: "eligible", engine: "splash")
        #expect(!dashboard.loadConfirmationMessage(for: other).contains("saved for this model first"))
    }

    @MainActor
    @Test
    func loadSavesPendingMemoryAndRuntimeOverridesBeforeLoading() async throws {
        let files = FileManager.default
        let directory = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: directory) }
        let executable = directory.appendingPathComponent("policy-fixture")
        let log = directory.appendingPathComponent("calls.log")
        let state = directory.appendingPathComponent("saved-expert.txt")
        let runtime = directory.appendingPathComponent("saved-state-format.txt")
        try "70%".write(to: state, atomically: false, encoding: .utf8)
        try "bf16".write(to: runtime, atomically: false, encoding: .utf8)
        try """
        #!/bin/sh
        printf '%s\\n' "$*" >> "\(log.path)"
        case "$1" in
          policy)
            case "$*" in
              *--moe-ssd-offload*)
                prev=""
                for a in "$@"; do
                  if [ "$prev" = "--moe-ssd-offload" ]; then printf '%s' "$a" > "\(state.path)"; fi
                  if [ "$prev" = "--state-format" ]; then printf '%s' "$a" > "\(runtime.path)"; fi
                  prev="$a"
                done
                printf '%s\\n' '{"fingerprint":"stamp-after-save"}' ;;
              *--save*) printf '%s\\n' '{"fingerprint":"stamp-after-save"}' ;;
              *) printf '{"fingerprint":"stamp-before","preferences":{"expert_memory":"%s","ple":"on","runtime":{"state_format":"%s"}}}\\n' "$(cat "\(state.path)")" "$(cat "\(runtime.path)")" ;;
            esac ;;
          serve) printf '%s\\n' '{"state":"loaded"}' ;;
          catalog) printf '%s\\n' '{"source":"omlx_discovery","models":[]}' ;;
          *) printf '%s\\n' '{}' ;;
        esac
        """.write(to: executable, atomically: false, encoding: .utf8)
        try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: executable.path)

        let dashboard = DashboardModel(bridge: CoreBridge(executableURL: executable))
        let target = try fixture("acme/MoE-35B", state: "eligible", engine: "splash")
        dashboard.applyCatalog(source: "omlx_discovery", rows: [target])
        dashboard.selectedID = target.id
        await dashboard.inspectSelected()
        #expect(dashboard.expertPercent == 70)
        #expect(dashboard.runtimeOverrides[.stateFormat] == "bf16")
        #expect(!dashboard.hasUnsavedPolicyEdits)

        dashboard.expertPercent = 45
        dashboard.runtimeOverrides[.stateFormat] = "auto"
        #expect(dashboard.hasUnsavedPolicyEdits)
        await dashboard.load(target)

        let calls = try String(contentsOf: log, encoding: .utf8)
        #expect(calls.contains("--moe-ssd-offload 45%"))
        #expect(calls.contains("--state-format auto"))
        #expect(try String(contentsOf: runtime, encoding: .utf8) == "auto")
        #expect(calls.contains("serve --model acme/MoE-35B"))
        let saveIndex = calls.range(of: "--moe-ssd-offload 45%")?.lowerBound
        let serveIndex = calls.range(of: "serve --model acme/MoE-35B")?.lowerBound
        #expect(saveIndex != nil && serveIndex != nil && saveIndex! < serveIndex!)
        #expect(!dashboard.hasUnsavedPolicyEdits)
        #expect(dashboard.errorMessage == nil)
    }

    @MainActor
    @Test
    func sidebarShowsOnlyLiveEligibleRowsFromMixedCatalog() throws {
        let dashboard = DashboardModel()
        let rows = [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
            try fixture("acme/Assigned-Eligible", state: "eligible", engine: "splash"),
            try fixture("acme/Assigned-But-Stale", state: "ineligible", engine: "splash"),
            try fixture("acme/Needs-Draft", state: "draft_required"),
            try fixture("acme/Draft-Helper", state: "helper"),
            try fixture("acme/Unknown-Verdict", state: "unknown"),
            try fixture("acme/Missing-Verdict"),
            try fixture("MarkItDown", state: "eligible", loaded: true, virtual: true),
        ]
        dashboard.applyCatalog(source: "omlx_discovery", rows: rows)

        #expect(dashboard.catalogAvailable)
        #expect(dashboard.eligibleModels.map(\.id) == ["acme/Assigned-Eligible", "acme/Zephyr-9B-oQ4"])
        #expect(dashboard.visibleModels.map(\.id) == dashboard.eligibleModels.map(\.id))
        #expect(dashboard.models.count == rows.count)
        #expect(dashboard.selectedID == "acme/Assigned-Eligible")
        #expect(dashboard.selectedModel?.id == "acme/Assigned-Eligible")
    }

    @MainActor
    @Test
    func searchFiltersEligibleRowsWithoutChangingSelectionOrDrafts() throws {
        let dashboard = DashboardModel()
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
            try fixture("acme/Quasar-3B-oQ4", state: "eligible"),
            try fixture("acme/Hidden-Model", state: "ineligible"),
        ])
        dashboard.selectedID = "acme/Quasar-3B-oQ4"
        dashboard.expertMode = "Percentage"
        dashboard.expertPercent = 42

        dashboard.searchText = "hidden"
        #expect(dashboard.visibleModels.isEmpty)
        #expect(dashboard.selectedID == "acme/Quasar-3B-oQ4")
        #expect(dashboard.expertMode == "Percentage")
        #expect(dashboard.expertPercent == 42)

        dashboard.searchText = "ZEPHYR"
        #expect(dashboard.visibleModels.map(\.id) == ["acme/Zephyr-9B-oQ4"])
        #expect(dashboard.selectedID == "acme/Quasar-3B-oQ4")

        dashboard.searchText = ""
        #expect(dashboard.visibleModels.count == 2)
        #expect(dashboard.selectedID == "acme/Quasar-3B-oQ4")
    }

    @MainActor
    @Test
    func selectionFallsBackWhenSelectedModelLosesEligibility() throws {
        let dashboard = DashboardModel()
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
            try fixture("acme/Quasar-3B-oQ4", state: "eligible"),
        ])
        dashboard.selectedID = "acme/Quasar-3B-oQ4"
        dashboard.expertMode = "Percentage"

        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
            try fixture("acme/Quasar-3B-oQ4", state: "ineligible"),
        ])
        #expect(dashboard.selectedID == "acme/Zephyr-9B-oQ4")
        #expect(dashboard.selectedModel?.id == "acme/Zephyr-9B-oQ4")
        #expect(dashboard.expertMode == "Inherit")
        #expect(!dashboard.canLoad("acme/Quasar-3B-oQ4"))

        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "ineligible"),
        ])
        #expect(dashboard.selectedID == nil)
        #expect(dashboard.selectedModel == nil)
        #expect(dashboard.eligibleModels.isEmpty)
    }

    @MainActor
    @Test
    func offlineAndFailedRefreshHideStaleRowsUntilLiveCatalogReturns() throws {
        let dashboard = DashboardModel()
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
        ])
        #expect(dashboard.selectedModel != nil)

        dashboard.applyCatalog(source: "offline_settings", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
        ])
        #expect(!dashboard.catalogAvailable)
        #expect(dashboard.offline)
        #expect(dashboard.eligibleModels.isEmpty)
        #expect(dashboard.visibleModels.isEmpty)
        #expect(dashboard.selectedID == nil)
        #expect(dashboard.selectedModel == nil)
        #expect(!dashboard.canLoad("acme/Zephyr-9B-oQ4"))

        dashboard.invalidateCatalog()
        #expect(!dashboard.catalogAvailable)
        #expect(dashboard.selectedModel == nil)

        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
        ])
        #expect(dashboard.catalogAvailable)
        #expect(dashboard.selectedID == "acme/Zephyr-9B-oQ4")
        #expect(dashboard.selectedModel?.id == "acme/Zephyr-9B-oQ4")
    }

    @MainActor
    @Test
    func malformedLiveCatalogIsUnavailableButAnEmptyCatalogIsValid() async throws {
        let files = FileManager.default
        let directory = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? files.removeItem(at: directory) }
        let executable = directory.appendingPathComponent("catalog-fixture")
        let dashboard = DashboardModel(bridge: CoreBridge(executableURL: executable))
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
        ])

        try """
        #!/bin/sh
        printf '%s\\n' '{"source":"omlx_discovery","models":{}}'
        """.write(to: executable, atomically: false, encoding: .utf8)
        try files.setAttributes([.posixPermissions: 0o700], ofItemAtPath: executable.path)
        await dashboard.refreshModels()
        #expect(!dashboard.catalogAvailable)
        #expect(dashboard.visibleModels.isEmpty)
        #expect(dashboard.selectedID == nil)
        #expect(dashboard.errorMessage != nil)

        try """
        #!/bin/sh
        printf '%s\\n' '{"source":"omlx_discovery","models":[]}'
        """.write(to: executable, atomically: false, encoding: .utf8)
        await dashboard.refreshModels()
        #expect(dashboard.catalogAvailable)
        #expect(dashboard.visibleModels.isEmpty)
        #expect(dashboard.errorMessage == nil)
    }

    @MainActor
    @Test
    func inspectionTargetSurvivesRefreshUnlessItsSelectionOrEngineChanges() throws {
        let dashboard = DashboardModel()
        let target = try fixture("acme/Zephyr-9B-oQ4", state: "eligible")
        dashboard.applyCatalog(source: "omlx_discovery", rows: [target])
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture(target.id, state: "eligible", loaded: true),
        ])
        #expect(dashboard.isCurrentInspectionTarget(target))

        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture(target.id, state: "eligible", engine: "splash", loaded: true),
        ])
        #expect(!dashboard.isCurrentInspectionTarget(target))

        let assigned = try #require(dashboard.selectedModel)
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture(target.id, state: "ineligible", engine: "splash", loaded: true),
        ])
        #expect(!dashboard.isCurrentInspectionTarget(assigned))
    }

    @MainActor
    @Test
    func hiddenLoadedModelStaysRecoverableAndBlocksCompetingLoads() throws {
        let dashboard = DashboardModel()
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Zephyr-9B-oQ4", state: "eligible"),
            try fixture("acme/Hidden-Loaded", state: "ineligible", loaded: true),
            try fixture("MarkItDown", state: "ineligible", loaded: true, virtual: true),
        ])

        #expect(dashboard.hiddenLoadedModel?.id == "acme/Hidden-Loaded")
        #expect(dashboard.presentKnownBlockers(for: dashboard.eligibleModels[0]))
        #expect(dashboard.blockingModels.map(\.id) == ["acme/Hidden-Loaded"])

        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            try fixture("acme/Hidden-Loaded", state: "ineligible", loaded: true),
            try fixture("MarkItDown", state: "ineligible", loaded: true, virtual: true),
        ])
        #expect(dashboard.eligibleModels.isEmpty)
        #expect(dashboard.selectedModel == nil)
        #expect(dashboard.hiddenLoadedModel?.id == "acme/Hidden-Loaded")
    }

    @MainActor
    @Test
    func loadRequiresCurrentLiveEligibilityNotSavedAssignmentOrPolicy() throws {
        let ready = ["state": "eligible", "reason": "oMLX evidence."]
        let gguf = try #require(ModelSummary.parse([
            "id": "Future GGUF", "model_format": "gguf", "splash_eligibility": ready,
        ]))
        let safetensors = try #require(ModelSummary.parse([
            "id": "Future MLX", "model_format": "safetensors", "splash_eligibility": ready,
        ]))
        let assignedWithoutEligibility = try #require(ModelSummary.parse([
            "id": "Future GGUF", "settings": ["external_engine": "splash"],
        ]))
        let dashboard = DashboardModel()
        dashboard.applyCatalog(source: "omlx_discovery", rows: [gguf, safetensors])

        #expect(dashboard.canLoad(gguf.id))
        #expect(dashboard.canLoad(safetensors.id))
        #expect(!gguf.needsSavedSplashAssignment)
        #expect(safetensors.needsSavedSplashAssignment)
        #expect(dashboard.settingsFingerprint == nil)

        dashboard.applyCatalog(source: "omlx_discovery", rows: [assignedWithoutEligibility])
        #expect(!dashboard.canLoad(gguf.id))
        #expect(!dashboard.canLoad(assignedWithoutEligibility.id))
    }
}
