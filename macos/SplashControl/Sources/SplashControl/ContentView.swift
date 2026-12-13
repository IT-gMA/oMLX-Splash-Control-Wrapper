import AppKit
import SwiftUI

struct ContentView: View {
    @ObservedObject var model: DashboardModel
    @Environment(\.scenePhase) private var phase
    @StateObject private var connection = OMLXConnection()
    @State private var samplingTarget: ModelSummary?

    var body: some View {
        NavigationSplitView {
            SidebarView(model: model, connection: connection, showSampling: { samplingTarget = $0 })
        } detail: {
            detail
        }
        .task {
            if model.autoRefreshOnLaunch { await model.refreshModels() }
        }
        .task(id: phase) {
            guard phase == .active else { return }
            await connection.monitor(model)
        }
        .task(id: [model.selectedID, model.selectedModel?.engine, model.selectedModel?.splashEligibility?.state.rawValue]) {
            await model.inspectSelected()
        }
        .task(id: "\(model.activeTab):\(model.selectedID ?? ""):\(phase):\(model.runtimePollSeconds)") {
            guard model.activeTab == "Runtime", phase == .active else { return }
            while !Task.isCancelled {
                await model.refreshRuntime()
                try? await Task.sleep(for: .seconds(model.runtimePollSeconds))
            }
        }
        .sheet(isPresented: $model.showingDoctor) {
            DoctorView(model: model)
        }
        .sheet(item: $samplingTarget) { target in
            SamplingPreview(target: target)
        }
        .alert("Splash Control error", isPresented: Binding(
            get: { model.errorMessage != nil },
            set: { if !$0 { model.errorMessage = nil } }
        )) {
            Button("OK", role: .cancel) { model.errorMessage = nil }
        } message: {
            Text(model.errorMessage ?? "Unknown error")
        }
        .confirmationDialog(
            model.confirmation?.title ?? "oMLX model",
            isPresented: Binding(get: { model.confirmation != nil }, set: { if !$0 { model.confirmation = nil } }),
            titleVisibility: .visible,
            presenting: model.confirmation
        ) { action in
            switch action {
            case .load(let target):
                Button("Load through oMLX") { Task { await model.load(target) } }
            case .unload(let target):
                Button("Stop & Unload", role: .destructive) { Task { await model.unload(target) } }
            case .reload(let target):
                Button("Save and reload") {
                    Task {
                        if model.selectedID == target.id {
                            await model.save(reload: true, assignSplash: target.needsSavedSplashAssignment)
                        }
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: { action in
            if case .load(let target) = action {
                Text(model.loadConfirmationMessage(for: target))
            } else {
                Text(action.message)
            }
        }
    }

    private var modelBlockers: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 8) {
                Label("Unload the current oMLX model before loading another", systemImage: "exclamationmark.circle")
                    .font(.headline)
                ForEach(model.blockingModels) { blocker in
                    HStack {
                        Text(blocker.displayName).lineLimit(1)
                        Spacer(minLength: 12)
                        if model.pendingUnloads.contains(blocker.id) {
                            Text("Unloading in oMLX").foregroundStyle(.secondary)
                        } else if blocker.loading {
                            Text("Loading in oMLX").foregroundStyle(.secondary)
                        } else {
                            Button("Stop & Unload…") { model.confirmation = .unload(blocker) }
                                .accessibilityLabel("Stop and unload \(blocker.displayName)")
                                .disabled(model.busy || model.offline)
                        }
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(4)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 8)
    }

    @ViewBuilder
    private var detail: some View {
        if let selected = model.selectedModel {
            selectedDetail(selected)
        } else {
            VStack(spacing: 0) {
                if !model.blockingModels.isEmpty { modelBlockers }
                if let hidden = model.hiddenLoadedModel {
                    hiddenLoadedRecovery(hidden)
                }
                Group {
                    if connection.isStarting {
                        ProgressView {
                            Text("Waiting for the oMLX gateway and model catalog…")
                        }
                    } else if connection.state == .reachable, model.awaitingManualCatalogRefresh {
                        ContentUnavailableView("Model library not refreshed", systemImage: "arrow.clockwise",
                                               description: Text("Press Refresh to load the live catalog."))
                    } else {
                        ContentUnavailableView(
                            model.catalogAvailable ? "No Splash-compatible models" : connection.title(catalogAvailable: false),
                            systemImage: "server.rack",
                            description: Text(model.catalogAvailable
                                ? "oMLX reports no model that can use Splash. Other models remain available in oMLX Admin."
                                : connection.description)
                        )
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                HStack(spacing: 12) {
                    if !model.catalogAvailable, connection.canRecover {
                        Button {
                            Task { await connection.recover(model) }
                        } label: {
                            Label(connection.action, systemImage: "power")
                        }
                        .buttonStyle(.borderedProminent)
                    }
                    Button {
                        Task { await model.refreshModels() }
                    } label: {
                        Label("Refresh", systemImage: "arrow.clockwise")
                    }
                    .disabled(connection.isStarting)
                    Button {
                        Task { await model.runDoctor() }
                    } label: {
                        Label("Run doctor", systemImage: "stethoscope")
                    }
                    Button("Check upstream releases") { Task { await model.checkUpdates() } }
                        .disabled(model.busy)
                }
                .padding(.bottom, 24)
                if !model.updateObject.isEmpty {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 12) {
                            if !model.updateObject.isEmpty { JSONBlock(value: model.updateObject) }
                        }
                        .padding(.horizontal, 20)
                        .padding(.bottom, 20)
                    }
                    .frame(maxHeight: 320)
                }
            }
            .toolbar {
                Button {
                    Task { await model.refreshModels() }
                } label: {
                    Label("Refresh", systemImage: "arrow.clockwise")
                }
            }
        }
    }

    @ViewBuilder
    private func hiddenLoadedRecovery(_ hidden: ModelSummary) -> some View {
        GroupBox {
            HStack(spacing: 12) {
                Label("Loaded in oMLX but not Splash-compatible", systemImage: "exclamationmark.circle")
                    .font(.headline)
                Text(hidden.displayName).lineLimit(1)
                Spacer(minLength: 12)
                if model.pendingUnloads.contains(hidden.id) {
                    Text("Unloading in oMLX").foregroundStyle(.secondary)
                } else if hidden.loading {
                    Text("Loading in oMLX").foregroundStyle(.secondary)
                } else {
                    Button("Stop & Unload…") { model.confirmation = .unload(hidden) }
                        .accessibilityLabel("Stop and unload \(hidden.displayName)")
                        .disabled(model.busy || model.offline || !model.catalogAvailable)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(4)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 8)
    }

    @ViewBuilder
    private func selectedDetail(_ selected: ModelSummary) -> some View {
            VStack(spacing: 0) {
                DetailHeader(model: selected)
                Divider()
                Picker("Inspector", selection: $model.activeTab) {
                    ForEach(AppPreferences.inspectorTabs, id: \.self) { tab in
                        Text(tab).tag(tab)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .padding(.horizontal, 20)
                .padding(.vertical, 12)
                Divider()
                if !model.blockingModels.isEmpty { modelBlockers }
                if let feedback = model.feedback {
                    Text(feedback).font(.callout).foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 20).padding(.top, 8)
                }
                ScrollView {
                    Group {
                        switch model.activeTab {
                        case "Memory":
                            MemoryView(model: model) {
                                if !model.presentKnownBlockers(for: selected) { model.confirmation = .reload(selected) }
                            }
                        case "Runtime":
                            RuntimeView(model: model)
                        case "Launch CLI":
                            LaunchView(model: model)
                        case "Integration":
                            IntegrationView(model: model)
                        default:
                            OverviewView(model: model, selected: selected)
                        }
                    }
                    .frame(maxWidth: 980, alignment: .topLeading)
                    .padding(20)
                }
            }
            .toolbar {
                ToolbarItemGroup {
                    Button {
                        Task { await model.inspectSelected() }
                    } label: {
                        Label("Inspect", systemImage: "doc.text.magnifyingglass")
                    }
                    Button {
                        Task { await model.dryRun() }
                    } label: {
                        Label("Dry Run", systemImage: "play.slash")
                    }
                    .disabled(!selected.canInspectSplashPolicy)
                    if selected.loaded && !selected.isVirtual {
                        Button {
                            model.confirmation = .unload(selected)
                        } label: {
                            LifecycleActionLabel(
                                title: "Unload",
                                systemImage: "eject",
                                busyLabel: "Unloading \(selected.displayName)",
                                busy: model.lifecycleBusy(for: selected.id)
                            )
                        }
                        .disabled(!model.lifecycleEndpointAllowed || selected.loading || model.offline || model.busy || model.pendingUnloads.contains(selected.id))
                    } else {
                        Button {
                            model.requestLoad(selected)
                        } label: {
                            LifecycleActionLabel(
                                title: "Load",
                                systemImage: "play.fill",
                                busyLabel: "Loading \(selected.displayName)",
                                busy: model.lifecycleBusy(for: selected.id)
                            )
                        }
                        .disabled(!model.canLoad(selected.id))
                    }
                }
            }
    }
}

private struct LifecycleActionLabel: View {
    let title: String
    let systemImage: String
    let busyLabel: String
    let busy: Bool

    var body: some View {
        Label {
            Text(title)
        } icon: {
            ZStack {
                if busy {
                    ProgressView()
                        .controlSize(.mini)
                        .transition(.opacity.combined(with: .scale(scale: 0.75)))
                } else {
                    Image(systemName: systemImage)
                        .transition(.opacity.combined(with: .scale(scale: 0.75)))
                }
            }
            .frame(width: 18, height: 18)
            .accessibilityLabel(busy ? busyLabel : title)
        }
        .animation(.smooth(duration: 0.2), value: busy)
    }
}

enum ModelAction {
    case load(ModelSummary)
    case unload(ModelSummary)
    case reload(ModelSummary)

    var title: String {
        switch self {
        case .load(let target): return "Load \(target.displayName) through oMLX?"
        case .unload(let target): return "Unload \(target.displayName) from oMLX?"
        case .reload(let target): return "Save policy and reload \(target.displayName) through oMLX?"
        }
    }

    var message: String {
        switch self {
        case .load(let target):
            let activation = "Splash Control will activate its wrapper and restart idle oMLX only if needed."
            if target.needsSavedSplashAssignment {
                return "This saves Splash as the model’s external engine in oMLX, which may also update its active profile. \(activation)"
            }
            return "oMLX will load this model through Splash. \(activation)"
        case .unload: return "oMLX will stop any active requests for this model and release its memory."
        case .reload(let target):
            if target.needsSavedSplashAssignment {
                return "This saves Splash as the model’s external engine in oMLX, which may also update its active profile, and loads it with the selected memory policy."
            }
            return "oMLX will reload the idle model using the selected memory policy."
        }
    }
}

private struct SidebarView: View {
    @ObservedObject var model: DashboardModel
    @ObservedObject var connection: OMLXConnection
    let showSampling: (ModelSummary) -> Void

    private var activeFilters: [String] {
        [model.modelFormatFilter, model.modelArchitectureFilter].compactMap { $0 }
    }

    var body: some View {
        VStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    TextField("Search models", text: $model.searchText)
                        .textFieldStyle(.roundedBorder)
                        .controlSize(.large)
                    sortAndFilterMenu
                }
                if !activeFilters.isEmpty {
                    HStack {
                        Text(activeFilters.joined(separator: " · "))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        Spacer()
                        Button("Clear filters") {
                            model.modelFormatFilter = nil
                            model.modelArchitectureFilter = nil
                        }
                        .buttonStyle(.borderless)
                    }
                }
            }
            .padding(.horizontal, 12)
            .padding(.top, 12)
            .padding(.bottom, 16)
            Divider()
            if model.visibleModels.isEmpty {
                sidebarEmptyState
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                List(selection: $model.selectedID) {
                    ForEach(model.visibleModels) { item in
                        ModelRow(model: item, selected: model.selectedID == item.id)
                            .tag(item.id)
                            .contextMenu { ModelContextMenu(model: model, target: item, showSampling: showSampling) }
                    }
                }
                .listStyle(.sidebar)
            }
            Divider()
            HStack {
                Image(systemName: "circle.fill")
                    .foregroundStyle(connection.isStarting ? .blue : connection.state == .reachable ? .green : .orange)
                    .font(.caption2)
                Text(connection.title(catalogAvailable: model.catalogAvailable ||
                                      (connection.state == .reachable && model.awaitingManualCatalogRefresh)))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .help(connection.endpoint ?? "Address is read from oMLX settings")
                Spacer()
                Button {
                    Task { await model.refreshModels() }
                } label: {
                    Image(systemName: "arrow.clockwise")
                }
                .buttonStyle(.borderless)
                .help("Refresh model discovery")
            }
            .padding(10)
        }
        .navigationSplitViewColumnWidth(min: 255, ideal: 290, max: 340)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button {
                    Task { await model.runDoctor() }
                } label: {
                    Image(systemName: "stethoscope")
                }
                .accessibilityLabel("Splash Control Doctor")
                .help("Run local diagnostics")
            }
        }
    }

    private var sortAndFilterMenu: some View {
        Menu {
            Picker("Sort by name", selection: $model.modelNameAscending) {
                Text("A–Z").tag(true)
                Text("Z–A").tag(false)
            }
            .pickerStyle(.menu)
            Picker("Format", selection: $model.modelFormatFilter) {
                Text("All formats").tag(nil as String?)
                Text("GGUF").tag(Optional("GGUF"))
                Text("MLX").tag(Optional("MLX"))
            }
            .pickerStyle(.menu)
            Picker("Architecture", selection: $model.modelArchitectureFilter) {
                Text("All architectures").tag(nil as String?)
                ForEach(model.modelArchitectures, id: \.self) { architecture in
                    Text(architecture).tag(Optional(architecture))
                }
            }
            .pickerStyle(.menu)
        } label: {
            Label("Sort and filter models", systemImage: "line.3.horizontal.decrease.circle")
                .labelStyle(.iconOnly)
        }
        .fixedSize()
        .help("Sort and filter models")
    }

    @ViewBuilder
    private var sidebarEmptyState: some View {
        if connection.state == .reachable, model.awaitingManualCatalogRefresh {
            ContentUnavailableView("Refresh to view models", systemImage: "arrow.clockwise")
        } else if !model.catalogAvailable {
            ContentUnavailableView(
                connection.title(catalogAvailable: false),
                systemImage: "server.rack",
                description: Text(connection.description)
            )
        } else if model.eligibleModels.isEmpty {
            ContentUnavailableView(
                "No Splash-compatible models",
                systemImage: "wave",
                description: Text("oMLX reports no model that can use Splash.")
            )
        } else {
            ContentUnavailableView(
                "No matching Splash models",
                systemImage: "magnifyingglass",
                description: Text("No Splash-compatible model matches your search and filters.")
            )
        }
    }
}

private struct ModelRow: View {
    let model: ModelSummary
    let selected: Bool

    private var format: String { model.libraryFormat ?? "Format unavailable" }
    private var status: String {
        if model.loading { return "Loading" }
        if model.loaded { return "Loaded" }
        return model.loadKnown ? "Not loaded" : "Load status unavailable"
    }
    private var subtitle: String {
        model.loading || model.loaded ? "\(format) · \(status)" : format
    }

    var body: some View {
        HStack(spacing: 10) {
            ZStack {
                RoundedRectangle(cornerRadius: 6)
                    .fill(selected ? Color.primary.opacity(0.12) : Color.teal.opacity(0.18))
                if selected {
                    Image(systemName: "bolt.horizontal.circle")
                } else {
                    Image(systemName: "bolt.horizontal.circle")
                        .foregroundStyle(Color.teal)
                }
            }
            .frame(width: 30, height: 30)
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(model.displayName)
                    .font(.body)
                    .lineLimit(1)
                if selected {
                    Text(subtitle)
                        .font(.caption.weight(.medium))
                } else {
                    Text(subtitle)
                        .font(.caption)
                        .foregroundStyle(model.loading || model.loaded ? .primary : .secondary)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(model.displayName), \(format), \(status)")
    }
}

private struct DetailHeader: View {
    let model: ModelSummary

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 5) {
                Text(model.displayName)
                    .font(.title2.weight(.semibold))
                Text(model.id)
                    .font(.caption.monospaced())
                    .foregroundStyle(.secondary)
                    .textSelection(.enabled)
            }
            Spacer()
            Label(
                model.loading ? "Loading" : model.loaded ? "Loaded" : model.loadKnown ? "Idle" : "Status unavailable",
                systemImage: model.loaded ? "checkmark.circle.fill" : model.loading ? "arrow.triangle.2.circlepath" : "moon.zzz"
            )
            .foregroundStyle(model.loaded ? .green : model.loading ? .orange : .secondary)
            .font(.callout)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 16)
        .background(.bar)
    }
}

private struct OverviewView: View {
    @ObservedObject var model: DashboardModel
    let selected: ModelSummary

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SectionHeader(
                title: "Checkpoint",
                subtitle: "Exact oMLX identity and bounded metadata evidence"
            )
            KeyValueGrid(items: [
                ("Exact ID", selected.id),
                ("Assigned engine", selected.engine ?? "No saved assignment"),
                ("Format", model.inspection?.format ?? selected.format),
                ("Architecture", model.inspection?.architecture ?? selected.architecture),
                ("Path", model.inspection?.path ?? selected.path),
            ])
            if let eligibility = selected.splashEligibility {
                Divider()
                SectionHeader(title: "Splash compatibility", subtitle: eligibility.reason)
                KeyValueGrid(items: [("Status", eligibility.state.label)] + (
                    eligibility.draftRepo.map { [("Required draft", $0)] } ?? []
                ))
            }
            if let inspection = model.inspection {
                Divider()
                SectionHeader(title: "Capabilities", subtitle: inspection.fingerprint)
                HStack(alignment: .top, spacing: 24) {
                    CapabilityColumn(title: "Routed experts", summary: inspection.moe)
                    CapabilityColumn(title: "PLE table", summary: inspection.ple)
                }
                Divider()
                KeyValueGrid(items: [
                    ("Checkpoint bytes", inspection.checkpointBytes.readableBytes),
                    ("Expert store", inspection.expertBytes?.readableBytes ?? "Unknown"),
                    ("PLE table", inspection.pleBytes?.readableBytes ?? (inspection.ple.state == "unsupported" ? "Not applicable" : "Unavailable")),
                ])
            } else if selected.canInspectSplashPolicy {
                Divider()
                ContentUnavailableView(
                    "Metadata not inspected",
                    systemImage: "doc.text.magnifyingglass",
                    description: Text("Use Inspect to read the bounded checkpoint headers.")
                )
                .frame(height: 150)
            }
        }
    }
}

private struct CapabilityColumn: View {
    let title: String
    let summary: CapabilitySummary

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack {
                Text(title).font(.headline)
                Spacer()
                StatusPill(text: summary.state)
            }
            Text(summary.reason)
                .font(.callout)
                .foregroundStyle(.secondary)
            ForEach(summary.evidence.prefix(2), id: \.self) { item in
                Text(item)
                    .font(.caption.monospaced())
                    .foregroundStyle(.tertiary)
                    .lineLimit(1)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct MemoryView: View {
    @ObservedObject var model: DashboardModel
    let confirmReload: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 24) {
            SectionHeader(
                title: "Routed expert residency",
                subtitle: "Percentage of routed-expert bytes to keep resident"
            )
            Picker("Expert mode", selection: $model.expertMode) {
                ForEach(["Inherit", "Percentage", "Fixed", "Auto", "All resident"], id: \.self) {
                    Text($0)
                }
            }
            .pickerStyle(.segmented)
            .disabled(model.inspection?.moe.state != "supported" || model.busy)

            switch model.expertMode {
            case "Percentage":
                HStack {
                    Slider(value: $model.expertPercent, in: 5...95, step: 1)
                    Text("\(Int(model.expertPercent))%")
                        .font(.headline.monospacedDigit())
                        .frame(width: 52, alignment: .trailing)
                }
                ProgressView(value: model.expertPercent, total: 100)
                    .tint(.teal)
            case "Fixed":
                TextField("Resident store size", text: $model.fixedMemory)
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 220)
                    .help("G/GiB are binary; GB is decimal.")
                Text("A fixed request strictly above 95% resolves to full residency only after a verified fit check.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            case "All resident":
                Label("Live loads are blocked until memory fit is verified.", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.orange)
            default:
                Text("Uses the effective oMLX setting and companion migration policy.")
                    .foregroundStyle(.secondary)
            }

            Divider()
            SectionHeader(
                title: "N-gram table",
                subtitle: "Enabled streams the full table with an automatic row cache"
            )
            Picker("PLE mode", selection: $model.pleMode) {
                ForEach(["Inherit", "Enabled", "Disabled"], id: \.self) { Text($0) }
            }
            .pickerStyle(.segmented)
            .disabled(model.inspection?.ple.state != "supported" || model.busy)

            Divider()
            SectionHeader(
                title: "Splash launch overrides",
                subtitle: "Per model, applied on the next Load or Reload. Auto keeps the upstream behavior."
            )
            VStack(alignment: .leading, spacing: 10) {
                ForEach(SplashRuntimeOverrides.Field.allCases, id: \.self) { field in
                    Picker(field.title, selection: Binding(
                        get: { model.runtimeOverrides[field] },
                        set: { model.runtimeOverrides[field] = $0 }
                    )) {
                        ForEach(runtimeChoices(for: field), id: \.self) { option in
                            Text(SplashRuntimeOverrides.Field.label(option)).tag(option)
                        }
                    }
                    .pickerStyle(.menu)
                    .frame(maxWidth: 380, alignment: .leading)
                }
                Text("NVFP4 KV cache requires Qwen4. Splash Auto can use INT8 activations where supported; forcing INT8 is unavailable. ANE Yes permits Splash to select eligible prefill work.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .disabled(model.inspection == nil || model.settingsFingerprint == nil || model.busy)

            if let inspection = model.inspection {
                Divider()
                SectionHeader(title: "Resolved preview", subtitle: "Requested and effective values remain separate")
                if let resident = inspection.policy.residentBytes, let streamed = inspection.policy.nonresidentBytes, resident + streamed > 0 {
                    ProgressView(value: Double(resident), total: Double(resident + streamed))
                        .accessibilityLabel("Estimated expert residency")
                    Text("\(resident.readableBytes) resident · \(streamed.readableBytes) streamed")
                        .font(.caption).foregroundStyle(.secondary)
                }
                KeyValueGrid(items: [
                    ("Expert policy", "\(inspection.policy.expertEffective) from \(inspection.policy.expertSource)"),
                    ("Expert resident", inspection.policy.expertPercent.isEmpty ? "Managed by Splash" : "\(inspection.policy.expertPercent)%"),
                    ("PLE policy", "\(inspection.policy.pleEffective) from \(inspection.policy.pleSource)"),
                    ("Forwarded", inspection.policy.additions.isEmpty ? "No memory flags" : inspection.policy.additions.joined(separator: " ")),
                ])
                RuntimeOverridePreview(inspection: inspection)
                ForEach(inspection.policy.warnings, id: \.self) { warning in
                    Label(warning, systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                        .font(.callout)
                }
            }

            HStack {
                Button {
                    Task { await model.dryRun() }
                } label: {
                    Label("Preview resolution", systemImage: "play.slash")
                }
                .disabled(model.dryRunCommand == nil || model.busy)
            }
            Toggle("Use this model’s saved oMLX memory preferences", isOn: $model.inheritanceApproved)
                .disabled(model.settingsFingerprint == nil || model.busy)
            if model.hasUnsavedPolicyEdits {
                Label(
                    "Unsaved changes — Load, Save, and Apply & Reload will use these values.",
                    systemImage: "exclamationmark.circle"
                )
                .font(.callout)
                .foregroundStyle(.orange)
            }
            HStack {
                Button("Save for next load") { Task { await model.save() } }
                Button("Reset companion override") { Task { await model.save(reset: true) } }
                Button("Apply & Reload…", action: confirmReload).disabled(!model.canLoad(model.selectedID))
            }.disabled(model.settingsFingerprint == nil || model.busy)
            if model.inheritanceApproved {
                Text("Saved oMLX off settings can request full residency on the next load.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let feedback = model.feedback {
                Text(feedback).font(.callout).foregroundStyle(.secondary)
            }
        }
    }

    private func runtimeChoices(for field: SplashRuntimeOverrides.Field) -> [String] {
        guard field == .kvFormat,
              model.runtimeOverrides[field] != "nvfp4",
              model.inspection?.runtimeNVFP4Supported != true
        else { return field.choices }
        return field.choices.filter { $0 != "nvfp4" }
    }
}

private struct RuntimeOverridePreview: View {
    let inspection: InspectionSummary

    var body: some View {
        if !inspection.runtimeArguments.isEmpty || !inspection.runtimeOmissions.isEmpty {
            KeyValueGrid(items: [
                ("Launch overrides", inspection.runtimeArguments.isEmpty ? "None" : inspection.runtimeArguments.joined(separator: " ")),
                ("Remove upstream flags", inspection.runtimeOmissions.isEmpty ? "None" : inspection.runtimeOmissions.joined(separator: " ")),
            ])
        }
    }
}

private struct RuntimeView: View {
    @ObservedObject var model: DashboardModel

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SectionHeader(
                title: "Runtime evidence",
                subtitle: "Visible-window polling every \(model.runtimePollSeconds) seconds (Settings); missing metrics stay unknown"
            )
            if !model.runtimeObject.isEmpty {
                JSONBlock(value: model.runtimeObject)
            } else {
                ContentUnavailableView(
                    "Runtime status unavailable",
                    systemImage: "waveform.path.ecg",
                    description: Text("Start oMLX and load the model through the verified lifecycle.")
                )
                .frame(height: 180)
            }
            Button {
                Task { await model.refreshModels() }
            } label: {
                Label("Refresh now", systemImage: "arrow.clockwise")
            }
        }
    }
}

private struct LaunchView: View {
    @ObservedObject var model: DashboardModel

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SectionHeader(
                title: "Resolved command",
                subtitle: "Argv is preserved as separate values; no shell interpolation"
            )
            Text(model.commandText())
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(Color(nsColor: .textBackgroundColor))
                .overlay {
                    RoundedRectangle(cornerRadius: 6)
                        .stroke(Color(nsColor: .separatorColor), lineWidth: 1)
                }
            HStack {
                Button {
                    let pasteboard = NSPasteboard.general
                    pasteboard.clearContents()
                    pasteboard.setString(model.commandText(), forType: .string)
                } label: {
                    Label("Copy", systemImage: "doc.on.doc")
                }
                Button {
                    Task { await model.dryRun() }
                } label: {
                    Label("Dry Run", systemImage: "play.slash")
                }
                .disabled(model.dryRunCommand == nil)
            }
            if let inspection = model.inspection {
                Divider()
                KeyValueGrid(items: [
                    ("Expert source", inspection.policy.expertSource),
                    ("PLE source", inspection.policy.pleSource),
                    ("Forwarded flags", inspection.policy.additions.joined(separator: " ")),
                ])
                RuntimeOverridePreview(inspection: inspection)
            }
        }
    }
}

private struct IntegrationView: View {
    @ObservedObject var model: DashboardModel

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SectionHeader(
                title: "Local integration",
                subtitle: "Doctor performs local checks; upstream release discovery is separate"
            )
            HStack {
                Button {
                    Task { await model.runDoctor() }
                } label: {
                    Label("Run doctor", systemImage: "stethoscope")
                }
                Button("Check upstream releases") { Task { await model.checkUpdates() } }.disabled(model.busy)
                Button {
                    Task { await model.refreshModels() }
                } label: {
                    Label("Refresh oMLX", systemImage: "arrow.clockwise")
                }
            }
            if !model.updateObject.isEmpty { JSONBlock(value: model.updateObject) }
        }
    }
}

private struct SectionHeader: View {
    let title: String
    let subtitle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(.headline)
            Text(subtitle).font(.caption).foregroundStyle(.secondary)
        }
    }
}

private struct StatusPill: View {
    let text: String

    var body: some View {
        Text(text.capitalized)
            .font(.caption.weight(.medium))
            .padding(.horizontal, 7)
            .padding(.vertical, 3)
            .background(.quaternary, in: Capsule())
    }
}

private struct KeyValueGrid: View {
    let items: [(String, String)]

    var body: some View {
        Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 20, verticalSpacing: 8) {
            ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                GridRow {
                    Text(item.0)
                        .foregroundStyle(.secondary)
                        .frame(minWidth: 120, alignment: .leading)
                    Text(item.1)
                        .textSelection(.enabled)
                        .lineLimit(2)
                }
            }
        }
    }
}

private struct JSONBlock: View {
    let value: Any

    var body: some View {
        ScrollView(.horizontal) {
            Text(rendered)
                .font(.system(.caption, design: .monospaced))
                .textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(12)
        .background(Color(nsColor: .textBackgroundColor))
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }

    private var rendered: String {
        guard JSONSerialization.isValidJSONObject(value),
              let data = try? JSONSerialization.data(
                withJSONObject: value,
                options: [.prettyPrinted, .sortedKeys]
              ),
              let text = String(data: data, encoding: .utf8) else {
            return String(describing: value)
        }
        return text
    }
}
