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
    @Published var confirmReload = false
    @Published var offline = true
    @Published var inheritanceApproved = false
    @Published var settingsFingerprint: String?
    @Published var feedback: String?
    @Published var runtimeObject: [String: Any] = [:]
    @Published var updateObject: [String: Any] = [:]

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
            let object = try await bridge.run(CoreCommand(arguments: ["catalog", "--json"]))
            self.offline = (object["source"] as? String) != "omlx_discovery"
            let rows = object["models"] as? [Any] ?? []
            self.models = rows.compactMap(ModelSummary.parse)
            self.statusObject = object
            if self.selectedID == nil || !self.models.contains(where: { $0.id == self.selectedID }) {
                self.selectedID = self.models.first?.id
            }
        }
    }

    func inspectSelected() async {
        inspection = nil
        settingsFingerprint = nil
        expertMode = "Inherit"
        pleMode = "Inherit"
        inheritanceApproved = false
        feedback = nil
        guard let model = selectedModel, model.isSplash else { return }
        await perform { bridge in
            let object = try await bridge.run(.inspect(model: model.id))
            let policy = try await bridge.run(CoreCommand(arguments: ["policy", "--model", model.id, "--json"]))
            guard self.selectedID == model.id, !Task.isCancelled else { return }
            self.inspection = InspectionSummary.parse(object)
            self.settingsFingerprint = policy["fingerprint"] as? String
            let saved = policy["preferences"] as? [String: Any] ?? [:]
            let expert = saved["expert_memory"] as? String ?? "inherit"
            if expert.hasSuffix("%"), let number = Double(expert.dropLast()) {
                self.expertMode = "Percentage"
                self.expertPercent = number
            } else if expert == "auto" { self.expertMode = "Auto" }
            else if expert == "off" { self.expertMode = "All resident" }
            else if expert != "inherit" { self.expertMode = "Fixed"; self.fixedMemory = expert }
            let ple = saved["ple"] as? String
            if ple == "on" || ple == "auto" { self.pleMode = "Enabled" }
            if ple == "off" { self.pleMode = "Disabled" }
            self.inheritanceApproved = (saved["inherit_approved"] as? Bool) == true
        }
    }

    func dryRun() async {
        guard let model = selectedModel else { return }
        await perform { bridge in
            let object = try await bridge.run(
                .dryRun(model: model.id, expert: self.expertArgument, ple: self.pleArgument)
            )
            guard self.selectedID == model.id, !Task.isCancelled else { return }
            self.inspection = InspectionSummary.parse(object)
            self.statusObject["last_dry_run"] = object
        }
    }

    func loadSelected() async {
        guard let model = selectedModel, model.isSplash, !offline else { return }
        await perform { bridge in
            let reply = try await bridge.run(.load(model: model.id, expert: nil, ple: nil))
            self.statusObject["last_load"] = reply
            self.feedback = "oMLX accepted the load. Check Runtime for status."
        }
        await refreshModels()
    }

    func save(reset: Bool = false, reload: Bool = false) async {
        guard let model = selectedModel, model.isSplash, let stamp = settingsFingerprint else { return }
        var args = ["policy", "--model", model.id, "--expected-fingerprint", stamp, "--json", reset ? "--reset" : "--save"]
        if let expert = expertArgument { args += ["--moe-ssd-offload", expert] }
        if pleArgument == "on" { args.append("--ple-ssd-offload") }
        if pleArgument == "off" { args.append("--no-ple-ssd-offload") }
        if inheritanceApproved { args.append("--approve-inheritance") }
        await perform { bridge in
            let result = try await bridge.run(CoreCommand(arguments: args))
            self.settingsFingerprint = result["fingerprint"] as? String
            self.feedback = reset ? "Companion override removed." : "Saved for the next load."
            if reload {
                let reply = try await bridge.run(CoreCommand(arguments: ["serve", "--model", model.id, "--reload", "--json"]))
                self.statusObject["last_load"] = reply
                self.feedback = "Reload requested through oMLX."
            }
        }
        if errorMessage == nil, selectedID == model.id {
            let message = feedback
            await inspectSelected()
            feedback = message
        }
    }

    func refreshRuntime() async {
        guard !offline, let bridge, let id = selectedID else { runtimeObject = [:]; return }
        do {
            let result = try await bridge.run(CoreCommand(arguments: ["status", "--model", id, "--json"]))
            if !Task.isCancelled, id == selectedID { runtimeObject = result }
        } catch {
            if !Task.isCancelled, id == selectedID { runtimeObject = [:] }
        }
    }

    func checkUpdates() async {
        await perform { bridge in
            self.updateObject = try await bridge.run(CoreCommand(arguments: ["update", "--check", "--json"]))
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
