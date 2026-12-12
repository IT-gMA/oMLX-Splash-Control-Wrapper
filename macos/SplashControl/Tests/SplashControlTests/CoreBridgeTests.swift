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
    }
}
