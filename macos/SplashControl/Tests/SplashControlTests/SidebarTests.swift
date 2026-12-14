import AppKit
import Foundation
import SwiftUI
import Testing
@testable import SplashControl

@MainActor
struct SidebarTests {
    @Test
    func modelDetailActionsCopyExactIDAndResolveSavedFolders() throws {
        let pasteboard = NSPasteboard.withUniqueName()
        defer { pasteboard.releaseGlobally() }
        #expect(ModelDetailActions.copy("Inkling-2-Mini-oQ4e-mtp", to: pasteboard))
        #expect(pasteboard.string(forType: .string) == "Inkling-2-Mini-oQ4e-mtp")

        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let modelDirectory = root.appendingPathComponent("owner/Exact Model", isDirectory: true)
        let shard = modelDirectory.appendingPathComponent("model.safetensors")
        try FileManager.default.createDirectory(at: modelDirectory, withIntermediateDirectories: true)
        try Data().write(to: shard)
        defer { try? FileManager.default.removeItem(at: root) }

        #expect(ModelDetailActions.folderURL(for: modelDirectory.path)?.standardizedFileURL
            == modelDirectory.standardizedFileURL)
        #expect(ModelDetailActions.folderURL(for: shard.path)?.standardizedFileURL
            == modelDirectory.standardizedFileURL)
        #expect(ModelDetailActions.folderURL(for: root.appendingPathComponent("missing").path) == nil)
        #expect(ModelDetailActions.folderURL(for: "relative/checkpoint") == nil)
    }

    @Test
    func modelRepositoryLinkRequiresAQualifiedSafeHuggingFaceID() throws {
        let qualified = try #require(ModelSummary.parse([
            "id": "Ternary-Bonsai-2.5-27B-PQ2_0",
            "display_name": "prism-ml/Ternary-Bonsai-2.5-27B-PQ2_0",
        ]))
        #expect(qualified.huggingFaceRepositoryID == "prism-ml/Ternary-Bonsai-2.5-27B-PQ2_0")
        #expect(qualified.huggingFaceURL?.absoluteString
            == "https://huggingface.co/prism-ml/Ternary-Bonsai-2.5-27B-PQ2_0")

        let qualifiedIDFallback = try #require(ModelSummary.parse([
            "id": "mlx-community/Inkling-2-Mini-oQ4e-mtp",
            "display_name": "Inkling-2-Mini-oQ4e-mtp",
        ]))
        #expect(qualifiedIDFallback.huggingFaceRepositoryID
            == "mlx-community/Inkling-2-Mini-oQ4e-mtp")

        let local = try #require(ModelSummary.parse([
            "id": "Local Model",
            "display_name": "Local Model",
        ]))
        #expect(local.huggingFaceURL == nil)

        let unsafe = try #require(ModelSummary.parse([
            "id": "id",
            "display_name": "https://example.test/owner/model",
        ]))
        #expect(unsafe.huggingFaceURL == nil)
    }

    @Test
    func commandShortcutTogglesSidebarVisibility() {
        #expect(SidebarShortcut.toggledVisibility(.all) == .detailOnly)
        #expect(SidebarShortcut.toggledVisibility(.detailOnly) == .all)
        #expect(SidebarShortcut.toggledVisibility(.doubleColumn) == .detailOnly)
    }

    @Test
    func keepsNameOrderWhenAStatusChangesAndCombinesFilters() throws {
        func row(_ id: String, _ name: String, format: String, architecture: String,
                 loaded: Bool = false, assigned: Bool = false) throws -> ModelSummary {
            try #require(ModelSummary.parse([
                "id": id,
                "display_name": name,
                "library_format": format,
                "architecture": architecture,
                "loaded": loaded,
                "settings": assigned ? ["external_engine": "splash"] : [:],
                "splash_eligibility": ["state": "eligible", "reason": "Available"],
            ]))
        }

        let suite = "local.splash-control.sidebar-tests.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let dashboard = DashboardModel(defaults: defaults)
        let alpha = try row("one", "Alpha", format: "MLX", architecture: "Qwen4")
        let beta = try row("two", "Beta", format: "GGUF", architecture: "Qwen4")
        let gamma = try row("three", "Gamma", format: "MLX", architecture: "Inkling", assigned: true)
        dashboard.applyCatalog(source: "omlx_discovery", rows: [gamma, beta, alpha])
        #expect(dashboard.visibleModels.map(\.id) == ["one", "two", "three"])

        dashboard.selectedID = gamma.id
        dashboard.applyCatalog(source: "omlx_discovery", rows: [
            alpha, beta, try row("three", "Gamma", format: "MLX", architecture: "Inkling", loaded: true),
        ])
        #expect(dashboard.visibleModels.map(\.id) == ["one", "two", "three"])
        #expect(dashboard.selectedID == gamma.id)

        dashboard.modelNameAscending = false
        #expect(dashboard.visibleModels.map(\.id) == ["three", "two", "one"])
        dashboard.modelFormatFilter = "MLX"
        #expect(dashboard.visibleModels.map(\.id) == ["three", "one"])
        dashboard.modelArchitectureFilter = "Qwen4"
        #expect(dashboard.visibleModels.map(\.id) == ["one"])
        dashboard.searchText = "BeTa"
        #expect(dashboard.visibleModels.isEmpty)
        #expect(dashboard.modelArchitectures == ["Inkling", "Qwen4"])
        #expect(dashboard.selectedID == gamma.id)
    }

    @Test
    func providerFilterUsesOnlyCurrentEligibleCatalogRows() throws {
        func row(_ id: String, _ name: String, state: String = "eligible") throws -> ModelSummary {
            try #require(ModelSummary.parse([
                "id": id,
                "display_name": name,
                "library_format": "MLX",
                "splash_eligibility": ["state": state, "reason": "Fixture"],
            ]))
        }

        let dashboard = DashboardModel()
        let alpha = try row("alpha", "vendor-b/Alpha")
        let beta = try row("vendor-b/beta", "Beta")
        let gamma = try row("gamma", "vendor-a/Gamma")
        let local = try row("local", "Local")
        let unsupported = try row("draft", "draft-only/Draft", state: "draft_required")
        dashboard.applyCatalog(source: "omlx_discovery", rows: [alpha, beta, gamma, local, unsupported])
        #expect(dashboard.modelProviders == ["vendor-a", "vendor-b"])

        dashboard.selectedID = gamma.id
        dashboard.modelProviderFilter = "vendor-b"
        dashboard.modelFormatFilter = "MLX"
        dashboard.searchText = "beta"
        #expect(dashboard.visibleModels.map(\.id) == [beta.id])
        #expect(dashboard.modelProviders == ["vendor-a", "vendor-b"])
        #expect(dashboard.selectedID == gamma.id)

        dashboard.searchText = ""
        dashboard.applyCatalog(source: "omlx_discovery", rows: [gamma, local])
        #expect(dashboard.modelProviderFilter == nil)
        #expect(dashboard.modelProviders == ["vendor-a"])
        #expect(dashboard.visibleModels.count == 2)

        dashboard.applyCatalog(source: "offline_settings", rows: [alpha])
        #expect(dashboard.modelProviders.isEmpty)
    }

    @Test
    func prefersCatalogMetadataAndSupportsKnownLegacyFormats() throws {
        let current = try #require(ModelSummary.parse([
            "id": "exact",
            "config_model_type": "qwen4_moe_text",
            "library_format": "MLX",
            "architecture": "Qwen4",
        ]))
        #expect(current.libraryFormat == "MLX")
        #expect(current.libraryArchitecture == "Qwen4")
        #expect(current.architecture == "qwen4_moe_text")

        let gguf = try #require(ModelSummary.parse(["id": "a", "model_format": "gguf"]))
        let mlx = try #require(ModelSummary.parse(["id": "b", "model_format": "safetensors"]))
        let unknown = try #require(ModelSummary.parse(["id": "name-contains-gguf"]))
        #expect(gguf.libraryFormat == "GGUF")
        #expect(!gguf.needsSavedSplashAssignment)
        #expect(mlx.libraryFormat == "MLX")
        #expect(unknown.libraryFormat == nil)
        #expect(unknown.libraryArchitecture == nil)
    }
}
