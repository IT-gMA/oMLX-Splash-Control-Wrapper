import Foundation
import SwiftUI

enum LifecycleOperation: Equatable {
    case loading(String)
    case unloading(String)

    var modelID: String {
        switch self {
        case .loading(let modelID), .unloading(let modelID):
            return modelID
        }
    }

    func isActive(for selectedID: String) -> Bool {
        modelID == selectedID
    }
}

@MainActor
final class DashboardModel: ObservableObject {
    @Published var models: [ModelSummary] = []
    @Published var selectedID: String?
    @Published var inspection: InspectionSummary?
    @Published var showingDoctor = false
    @Published private(set) var doctorRunning = false
    @Published private(set) var doctorError: String?
    @Published private(set) var doctorObject: [String: Any] = [:]
    @Published var errorMessage: String?
    @Published private var operationsInProgress = 0
    var busy: Bool { operationsInProgress > 0 }
    @Published var searchText = ""
    @Published var modelNameAscending = true {
        didSet { defaults.set(modelNameAscending, forKey: AppPreferences.sortAscendingKey) }
    }
    @Published var runtimePollSeconds = AppPreferences.defaultRuntimePoll {
        didSet { defaults.set(runtimePollSeconds, forKey: AppPreferences.runtimePollKey) }
    }
    @Published var autoRefreshOnLaunch = true {
        didSet { defaults.set(autoRefreshOnLaunch, forKey: AppPreferences.autoRefreshKey) }
    }
    @Published var confirmBeforeLoad = true {
        didSet { defaults.set(confirmBeforeLoad, forKey: AppPreferences.confirmLoadKey) }
    }
    @Published var reopenLastTab = false {
        didSet {
            defaults.set(reopenLastTab, forKey: AppPreferences.reopenTabKey)
            if reopenLastTab { defaults.set(activeTab, forKey: AppPreferences.lastTabKey) }
        }
    }
    @Published var modelFormatFilter: String?
    @Published var modelArchitectureFilter: String?
    @Published var modelProviderFilter: String?
    @Published var expertMode = "Inherit"
    @Published var expertPercent = 70.0
    @Published var fixedMemory = "12G"
    @Published var pleMode = "Inherit"
    @Published var runtimeOverrides = SplashRuntimeOverrides()
    private var savedRuntimeOverrides = SplashRuntimeOverrides()
    var savedExpertArgument: String?
    var savedPleArgument: String?
    var savedInheritanceApproved = false
    @Published var activeTab = AppPreferences.defaultInspectorTab {
        didSet { defaults.set(activeTab, forKey: AppPreferences.lastTabKey) }
    }
    @Published var confirmation: ModelAction?
    @Published var blockingModels: [ModelSummary] = []
    @Published private(set) var pendingUnloads: Set<String> = []
    @Published private(set) var lifecycleOperation: LifecycleOperation?
    @Published var offline = true
    @Published var lifecycleEndpointAllowed = true
    @Published private(set) var catalogAvailable = false
    @Published var inheritanceApproved = false
    @Published var settingsFingerprint: String?
    @Published var feedback: String?
    @Published var runtimeObject: [String: Any] = [:]
    @Published var updateObject: [String: Any] = [:]

    private var bridge: CoreBridge?
    private var catalogGeneration = 0
    private let defaults: UserDefaults
    private var hasRequestedCatalog = false

    init(bridge: CoreBridge? = nil, defaults: UserDefaults = .standard) {
        self.defaults = defaults
        self.bridge = bridge ?? (try? CoreBridge.locate())
        _modelNameAscending = Published(initialValue: defaults.object(forKey: AppPreferences.sortAscendingKey) as? Bool ?? true)
        _runtimePollSeconds = Published(initialValue: AppPreferences.clampedRuntimePoll(defaults.integer(forKey: AppPreferences.runtimePollKey)))
        _autoRefreshOnLaunch = Published(initialValue: defaults.object(forKey: AppPreferences.autoRefreshKey) as? Bool ?? true)
        _confirmBeforeLoad = Published(initialValue: defaults.object(forKey: AppPreferences.confirmLoadKey) as? Bool ?? true)
        let restoresTab = defaults.bool(forKey: AppPreferences.reopenTabKey)
        _reopenLastTab = Published(initialValue: restoresTab)
        if restoresTab, let savedTab = defaults.string(forKey: AppPreferences.lastTabKey),
           AppPreferences.inspectorTabs.contains(savedTab) {
            _activeTab = Published(initialValue: savedTab)
        }
    }

    var awaitingManualCatalogRefresh: Bool {
        !autoRefreshOnLaunch && !hasRequestedCatalog
    }

    func needsLoadConfirmation(for target: ModelSummary) -> Bool {
        confirmBeforeLoad || target.needsSavedSplashAssignment || (target.id == selectedID && hasUnsavedPolicyEdits)
    }

    func requestLoad(_ target: ModelSummary) {
        guard canLoad(target.id), !presentKnownBlockers(for: target) else { return }
        if needsLoadConfirmation(for: target) {
            confirmation = .load(target)
        } else {
            Task { await load(target) }
        }
    }

    var selectedModel: ModelSummary? {
        guard catalogAvailable, let selectedID else { return nil }
        return eligibleModels.first { $0.id == selectedID }
    }

    func isCurrentInspectionTarget(_ target: ModelSummary) -> Bool {
        guard let selectedModel else { return false }
        return selectedModel.id == target.id && selectedModel.engine == target.engine
    }

    var eligibleModels: [ModelSummary] {
        guard catalogAvailable else { return [] }
        return Self.displayOrder(models.filter(\.isSplashEligible), ascending: modelNameAscending)
    }

    var visibleModels: [ModelSummary] {
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        return eligibleModels.filter {
            (modelFormatFilter == nil || modelFormatFilter == $0.libraryFormat)
                && (modelArchitectureFilter == nil || modelArchitectureFilter == $0.libraryArchitecture)
                && (modelProviderFilter == nil || modelProviderFilter == $0.provider)
                && (query.isEmpty || $0.id.localizedCaseInsensitiveContains(query)
                    || $0.displayName.localizedCaseInsensitiveContains(query))
        }
    }

    var modelArchitectures: [String] {
        var options = Set(eligibleModels.compactMap(\.libraryArchitecture))
        if let modelArchitectureFilter { options.insert(modelArchitectureFilter) }
        return options.sorted { $0.localizedStandardCompare($1) == .orderedAscending }
    }

    var modelProviders: [String] {
        guard catalogAvailable else { return [] }
        return Set(models.lazy.filter(\.isSplashEligible).compactMap(\.provider))
            .sorted { $0.localizedStandardCompare($1) == .orderedAscending }
    }

    var hiddenLoadedModel: ModelSummary? {
        guard catalogAvailable else { return nil }
        let eligibleIDs = Set(eligibleModels.map(\.id))
        let hidden = Self.displayOrder(models.filter {
            !eligibleIDs.contains($0.id) && !$0.isVirtual && ($0.loaded || $0.loading)
        })
        return hidden.first(where: \.loaded) ?? hidden.first
    }

    static func displayOrder(_ values: [ModelSummary], ascending: Bool = true) -> [ModelSummary] {
        values.sorted { lhs, rhs in
            let order = lhs.displayName.localizedStandardCompare(rhs.displayName)
            if order == .orderedSame { return lhs.id < rhs.id }
            return order == (ascending ? .orderedAscending : .orderedDescending)
        }
    }

    func applyCatalog(source: String?, rows: [ModelSummary]) {
        catalogGeneration += 1
        models = rows
        catalogAvailable = source == "omlx_discovery"
        offline = !catalogAvailable
        if catalogAvailable {
            pendingUnloads.subtract(models.filter { $0.loadKnown && !$0.loaded }.map(\.id))
            let blockedIDs = Set(blockingModels.map(\.id))
            blockingModels = models.filter { blockedIDs.contains($0.id) && ($0.loaded || $0.loading) }
        } else {
            blockingModels = []
        }
        if let selected = models.first(where: { $0.id == selectedID }),
           selected.loadKnown,
           !selected.loaded,
           let feedback,
           feedback.contains("is loaded in oMLX") {
            self.feedback = "\(selected.displayName) is idle; oMLX released it."
        }
        let eligible = eligibleModels
        if let provider = modelProviderFilter, !eligible.contains(where: { $0.provider == provider }) {
            modelProviderFilter = nil
        }
        if selectedID == nil || !eligible.contains(where: { $0.id == selectedID }) {
            let previous = selectedID
            selectedID = eligible.first?.id
            if previous != selectedID {
                resetPolicyEditor()
                runtimeObject = [:]
                if confirmation != nil { confirmation = nil }
            }
        }
    }

    func invalidateCatalog() {
        catalogGeneration += 1
        catalogAvailable = false
        offline = true
        modelProviderFilter = nil
        selectedID = nil
        resetPolicyEditor()
        runtimeObject = [:]
        confirmation = nil
        blockingModels = []
    }

    var dryRunCommand: CoreCommand? {
        guard let model = selectedModel, model.canInspectSplashPolicy else { return nil }
        return CoreCommand.dryRun(
            model: model.id,
            expert: expertArgument,
            ple: pleArgument,
            runtimeArguments: runtimeOverrides.arguments(replacing: savedRuntimeOverrides)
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

    var hasUnsavedPolicyEdits: Bool {
        expertArgument != savedExpertArgument
            || pleArgument != savedPleArgument
            || inheritanceApproved != savedInheritanceApproved
            || runtimeOverrides != savedRuntimeOverrides
    }

    func loadConfirmationMessage(for target: ModelSummary) -> String {
        var message = ModelAction.load(target).message
        if target.id == selectedID, hasUnsavedPolicyEdits {
            message += " Your current Memory settings will be saved for this model first."
        }
        return message
    }

    func refreshModels() async {
        hasRequestedCatalog = true
        let generation = catalogGeneration + 1
        catalogGeneration = generation
        do {
            guard let bridge else {
                if generation == catalogGeneration { invalidateCatalog() }
                errorMessage = BridgeError.executableUnavailable.localizedDescription
                return
            }
            operationsInProgress += 1
            errorMessage = nil
            defer { operationsInProgress -= 1 }
            let object = try await bridge.run(CoreCommand(arguments: ["catalog", "--json"]))
            guard generation == catalogGeneration, !Task.isCancelled else { return }
            guard let source = object["source"] as? String,
                  source == "omlx_discovery" || source == "offline_settings",
                  let rows = object["models"] as? [[String: Any]] else {
                throw BridgeError.invalidJSON
            }
            applyCatalog(source: source, rows: rows.compactMap(ModelSummary.parse))
        } catch is CancellationError {
            return
        } catch {
            guard generation == catalogGeneration, !Task.isCancelled else { return }
            invalidateCatalog()
            errorMessage = error.localizedDescription
        }
    }

    func inspectSelected() async {
        resetPolicyEditor()
        feedback = nil
        guard let model = selectedModel, model.canInspectSplashPolicy else { return }
        await perform { bridge in
            let object = try await bridge.run(.inspect(model: model.id))
            let policy = try await bridge.run(CoreCommand(arguments: ["policy", "--model", model.id, "--json"]))
            guard self.isCurrentInspectionTarget(model), !Task.isCancelled else { return }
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
            self.runtimeOverrides = SplashRuntimeOverrides(saved["runtime"])
            self.savedRuntimeOverrides = self.runtimeOverrides
            self.savedExpertArgument = self.expertArgument
            self.savedPleArgument = self.pleArgument
            self.savedInheritanceApproved = self.inheritanceApproved
        }
    }

    private func resetPolicyEditor() {
        inspection = nil
        settingsFingerprint = nil
        expertMode = "Inherit"
        pleMode = "Inherit"
        inheritanceApproved = false
        savedExpertArgument = nil
        savedPleArgument = nil
        savedInheritanceApproved = false
        runtimeOverrides = SplashRuntimeOverrides()
        savedRuntimeOverrides = SplashRuntimeOverrides()
    }

    func dryRun() async {
        guard let model = selectedModel, let command = dryRunCommand else { return }
        await perform { bridge in
            let object = try await bridge.run(command)
            guard self.isCurrentInspectionTarget(model), !Task.isCancelled else { return }
            self.inspection = InspectionSummary.parse(object)
        }
    }

    func presentKnownBlockers(for target: ModelSummary) -> Bool {
        guard !offline else { return false }
        blockingModels = models.filter { $0.id != target.id && !$0.isVirtual && ($0.loaded || $0.loading) }
        return !blockingModels.isEmpty
    }

    func canLoad(_ modelID: String?) -> Bool {
        guard let modelID, lifecycleEndpointAllowed, !offline, !busy, !pendingUnloads.contains(modelID),
              let target = models.first(where: { $0.id == modelID }) else { return false }
        return target.isSplashEligible && !target.loading
    }

    func load(_ target: ModelSummary) async {
        guard canLoad(target.id) else { return }
        if target.id == selectedID, hasUnsavedPolicyEdits {
            guard settingsFingerprint != nil else {
                errorMessage = "Reload the model’s Memory settings before saving them and loading."
                return
            }
            await save()
            guard errorMessage == nil, selectedID == target.id, canLoad(target.id) else { return }
        }
        lifecycleOperation = .loading(target.id)
        defer { lifecycleOperation = nil }
        blockingModels = []
        await perform { bridge in
            let reply = try await bridge.run(
                .load(model: target.id, assignSplash: target.needsSavedSplashAssignment)
            )
            self.feedback = reply["state"] as? String == "already_loaded"
                ? "\(target.displayName) is already loaded."
                : "\(target.displayName) is loaded in oMLX."
        }
        if errorMessage == nil { await refreshModels() }
    }

    func unload(_ target: ModelSummary) async {
        guard lifecycleEndpointAllowed, !target.isVirtual, !offline, !busy, !pendingUnloads.contains(target.id) else { return }
        lifecycleOperation = .unloading(target.id)
        defer { lifecycleOperation = nil }
        await perform { bridge in
            let reply = try await bridge.run(.unload(model: target.id))
            if reply["state"] as? String == "unload_requested" {
                self.pendingUnloads.insert(target.id)
                self.feedback = "oMLX is finishing the unload for \(target.displayName). Refresh to check its status."
            } else {
                self.feedback = "\(target.displayName) is unloaded."
            }
        }
        if errorMessage == nil { await refreshModels() }
    }

    func lifecycleBusy(for modelID: String) -> Bool {
        lifecycleOperation?.isActive(for: modelID) == true
    }

    func save(reset: Bool = false, reload: Bool = false, assignSplash: Bool = false) async {
        guard let model = selectedModel, model.canInspectSplashPolicy,
              let stamp = settingsFingerprint, !busy else { return }
        if reload, !canLoad(model.id) || presentKnownBlockers(for: model) { return }
        var args = [
            "policy",
            "--model",
            model.id,
            "--expected-fingerprint",
            stamp,
            "--json",
            reset ? "--reset" : "--save",
        ]
        if let expert = expertArgument { args += ["--moe-ssd-offload", expert] }
        if pleArgument == "on" { args.append("--ple-ssd-offload") }
        if pleArgument == "off" { args.append("--no-ple-ssd-offload") }
        if inheritanceApproved { args.append("--approve-inheritance") }
        if !reset { args += runtimeOverrides.arguments(replacing: savedRuntimeOverrides) }
        await perform { bridge in
            let result = try await bridge.run(CoreCommand(arguments: args))
            self.settingsFingerprint = result["fingerprint"] as? String
            if reset {
                self.savedExpertArgument = nil
                self.savedPleArgument = nil
                self.savedInheritanceApproved = false
                self.savedRuntimeOverrides = SplashRuntimeOverrides()
            } else {
                self.savedExpertArgument = self.expertArgument
                self.savedPleArgument = self.pleArgument
                self.savedInheritanceApproved = self.inheritanceApproved
                self.savedRuntimeOverrides = self.runtimeOverrides
            }
            self.feedback = reset ? "Companion override removed." : "Saved for the next load."
            if reload {
                _ = try await bridge.run(.load(model: model.id, reload: true, assignSplash: assignSplash))
                self.feedback = "Reload requested through oMLX."
            }
        }
        if reload, errorMessage == nil { await refreshModels() }
        if errorMessage == nil, selectedID == model.id {
            let message = feedback
            await inspectSelected()
            feedback = message
        }
    }

    func refreshRuntime() async {
        guard catalogAvailable, !offline, let bridge, let id = selectedID else { runtimeObject = [:]; return }
        let generation = catalogGeneration
        do {
            let result = try await bridge.run(CoreCommand(arguments: ["status", "--model", id, "--json"]))
            if !Task.isCancelled, id == selectedID, generation == catalogGeneration { runtimeObject = result }
        } catch {
            if !Task.isCancelled, id == selectedID, generation == catalogGeneration { runtimeObject = [:] }
        }
    }

    func checkUpdates() async {
        await perform { bridge in
            self.updateObject = try await bridge.run(CoreCommand(arguments: ["update", "--check", "--json"]))
        }
    }

    func runDoctor() async {
        showingDoctor = true
        guard !doctorRunning else { return }
        doctorRunning = true
        doctorError = nil
        doctorObject = [:]
        defer { doctorRunning = false }
        do {
            let diagnosticBridge = try bridge ?? CoreBridge.locate()
            let report = try await diagnosticBridge.run(.doctor())
            guard let checks = report["checks"] as? [String: Any], !checks.isEmpty else {
                throw BridgeError.invalidJSON
            }
            doctorObject = report
        } catch {
            if !Task.isCancelled {
                doctorError = error.localizedDescription
            }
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
        operationsInProgress += 1
        errorMessage = nil
        defer { operationsInProgress -= 1 }
        do {
            try await operation(bridge)
        } catch BridgeError.loadBlocked(let message, let models) {
            blockingModels = models
            if models.isEmpty { errorMessage = message }
        } catch is CancellationError {
            return
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}
