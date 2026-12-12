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
    func loadNeverKeepsDryRun() {
        let command = CoreCommand.load(
            model: "Exact Model",
            expert: nil,
            ple: nil
        )

        #expect(!command.arguments.contains("--dry-run"))
        #expect(command.arguments.contains("--json"))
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
            "settings": ["external_engine": "splash"],
        ]))

        #expect(model.id == "Exact Model")
        #expect(model.isSplash)
        #expect(model.loaded)
    }
}
