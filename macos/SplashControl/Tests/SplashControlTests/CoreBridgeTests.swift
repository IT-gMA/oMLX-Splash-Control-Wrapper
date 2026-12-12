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
        #expect(model.catalogGroup == .splashAssigned)
        #expect(model.splashEligibility == nil)
    }

    @Test
    func groupsDiscoveredEligibilityWithoutChangingEngineAssignment() throws {
        let groups: [(String, ModelSummary.CatalogGroup)] = [
            ("eligible", .splashEligible),
            ("draft_required", .needsDraft),
            ("ineligible", .other),
            ("unknown", .other),
            ("helper", .helpers),
            ("new_upstream_state", .other),
        ]
        for (state, group) in groups {
            let model = try #require(ModelSummary.parse([
                "id": "Future Model",
                "splash_eligibility": [
                    "state": state,
                    "reason": "oMLX evidence.",
                    "draft_repo": "org/exact-draft",
                ],
            ]))
            #expect(model.catalogGroup == group)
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
        #expect(assignedWithoutDraft.catalogGroup == .needsDraft)
        #expect(!assignedWithoutDraft.isSplashEligible)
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
        dashboard.models = [gguf, safetensors]

        #expect(!dashboard.canLoad(gguf.id))
        dashboard.offline = false
        #expect(dashboard.canLoad(gguf.id))
        #expect(dashboard.canLoad(safetensors.id))
        #expect(!gguf.needsSavedSplashAssignment)
        #expect(safetensors.needsSavedSplashAssignment)
        #expect(dashboard.settingsFingerprint == nil)

        dashboard.models = [assignedWithoutEligibility]
        #expect(!dashboard.canLoad(gguf.id))
    }
}
