import Foundation
import SwiftUI

@MainActor
final class DashboardModel: ObservableObject {
    @Published var models: [ModelSummary] = []
    @Published var selectedID: String?
    @Published var inspection: InspectionSummary?
    @Published var statusObject: [String: Any] = [:]
    @Published var doctorObject: [String: Any] = [:]
    @Published var errorMessage: String?
    @Published var busy = false
    @Published var searchText = ""
    @Published var expertMode = "Inherit"
    @Published var expertPercent = 70.0
    @Published var fixedMemory = "12G"
    @Published var pleMode = "Inherit"
    @Published var activeTab = "Overview"
    @Published var confirmLoad = false

    private var bridge: CoreBridge?

    init(bridge: CoreBridge? = nil) {
        self.bridge = bridge
        if bridge == nil {
            self.bridge = try? CoreBridge.locate()
        }
    }

    var selectedModel: ModelSummary? {
        models.first { $0.id == selectedID }
    }

    var visibleModels: [ModelSummary] {
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        let filtered = query.isEmpty ? models : models.filter {
            $0.id.localizedCaseInsensitiveContains(query)
                || $0.displayName.localizedCaseInsensitiveContains(query)
        }
        return filtered.sorted { lhs, rhs in
            if lhs.loaded != rhs.loaded { return lhs.loaded }
            if lhs.isSplash != rhs.isSplash { return lhs.isSplash }
            return lhs.displayName.localizedCaseInsensitiveCompare(rhs.displayName) == .orderedAscending
        }
    }

    var dryRunCommand: CoreCommand? {
        guard let model = selectedModel else { return nil }
        return CoreCommand.dryRun(
            model: model.id,
            expert: expertArgument,
            ple: pleArgument
        )
    }

    var expertArgument: String? {
        switch expertMode {
        case "Percentage": return "\(Int(expertPercent))%"
        case "Fixed": return fixedMemory.trimmingCharacters(in: .whitespaces)
        case "Auto": return "auto"
        case "All resident": return "off"
        default: return nil
        }
    }

    var pleArgument: String? {
        switch pleMode {
        case "Enabled": return "on"
        case "Disabled": return "off"
        default: return nil
        }
    }

    func refreshModels() async {
        await perform { bridge in
            let object = try await bridge.run(.status())
            let rows = object["models"] as? [Any] ?? []
            self.models = rows.compactMap(ModelSummary.parse)
            self.statusObject = object
            if self.selectedID == nil || !self.models.contains(where: { $0.id == self.selectedID }) {
                self.selectedID = self.models.first?.id
            }
        }
    }

    func inspectSelected() async {
        guard let model = selectedModel else { return }
        await perform { bridge in
            let object = try await bridge.run(.inspect(model: model.id))
            self.inspection = InspectionSummary.parse(object)
        }
    }

    func dryRun() async {
        guard let model = selectedModel else { return }
        await perform { bridge in
            let object = try await bridge.run(
                .dryRun(model: model.id, expert: self.expertArgument, ple: self.pleArgument)
            )
            self.inspection = InspectionSummary.parse(object)
            self.statusObject["last_dry_run"] = object
        }
    }

    func loadSelected() async {
        guard let model = selectedModel, model.isSplash else { return }
        await perform { bridge in
            let object = try await bridge.run(
                .load(model: model.id, expert: self.expertArgument, ple: self.pleArgument)
            )
            self.statusObject["last_load"] = object
            await self.refreshModels()
        }
    }

    func runDoctor() async {
        await perform { bridge in
            self.doctorObject = try await bridge.run(.doctor())
        }
    }

    func commandText() -> String {
        guard let bridge, let command = dryRunCommand else {
            return "The companion CLI is unavailable."
        }
        return bridge.commandText(command)
    }

    private func perform(_ operation: (CoreBridge) async throws -> Void) async {
        guard let bridge else {
            errorMessage = BridgeError.executableUnavailable.localizedDescription
            return
        }
        busy = true
        errorMessage = nil
        defer { busy = false }
        do {
            try await operation(bridge)
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}
