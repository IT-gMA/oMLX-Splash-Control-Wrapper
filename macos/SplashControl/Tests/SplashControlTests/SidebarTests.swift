import Foundation
import SwiftUI
import Testing
@testable import SplashControl

@MainActor
struct SidebarTests {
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
