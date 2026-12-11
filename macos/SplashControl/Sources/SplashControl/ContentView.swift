import AppKit
import Combine
import SwiftUI

struct ContentView: View {
    @ObservedObject var model: DashboardModel
    private let tabs = ["Overview", "Memory", "Runtime", "Launch CLI", "Integration"]
    private let runtimeTimer = Timer.publish(every: 5, on: .main, in: .common).autoconnect()

    var body: some View {
        NavigationSplitView {
            SidebarView(model: model)
        } detail: {
            detail
        }
        .task {
            await model.refreshModels()
        }
        .onChange(of: model.selectedID) { _, _ in
            Task { await model.inspectSelected() }
        }
        .onReceive(runtimeTimer) { _ in
            if model.activeTab == "Runtime" {
                Task { await model.refreshModels() }
            }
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
            "Load \(model.selectedModel?.displayName ?? "model") through oMLX?",
            isPresented: $model.confirmLoad,
            titleVisibility: .visible
        ) {
            Button("Load through oMLX", role: .destructive) {
                Task { await model.loadSelected() }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("The app will request the official oMLX load route. No standalone Splash server is started.")
        }
    }

    @ViewBuilder
    private var detail: some View {
        if let selected = model.selectedModel {
            VStack(spacing: 0) {
                DetailHeader(model: selected)
                Divider()
                Picker("Inspector", selection: $model.activeTab) {
                    ForEach(tabs, id: \.self) { tab in
                        Text(tab).tag(tab)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .padding(.horizontal, 20)
                .padding(.vertical, 12)
                Divider()
                ScrollView {
                    Group {
                        switch model.activeTab {
                        case "Memory":
                            MemoryView(model: model)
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
                    if model.busy {
                        ProgressView().controlSize(.small)
                    }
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
                    .disabled(!selected.isSplash)
                    Button {
                        model.confirmLoad = true
                    } label: {
                        Label("Load", systemImage: "play.fill")
                    }
                    .disabled(!selected.isSplash || selected.loaded || selected.loading)
                }
            }
        } else {
            ContentUnavailableView(
                "No oMLX model selected",
                systemImage: "server.rack",
                description: Text("The companion is read-only until the oMLX catalog is available.")
            )
            .toolbar {
                Button {
                    Task { await model.refreshModels() }
                } label: {
                    Label("Refresh", systemImage: "arrow.clockwise")
                }
            }
        }
    }
}

private struct SidebarView: View {
    @ObservedObject var model: DashboardModel

    var body: some View {
        VStack(spacing: 0) {
            TextField("Search models", text: $model.searchText)
                .textFieldStyle(.roundedBorder)
                .controlSize(.large)
                .padding(10)
            Divider()
            List(selection: $model.selectedID) {
                modelSection(title: "Splash", values: model.visibleModels.filter(\.isSplash))
                modelSection(title: "Other engines", values: model.visibleModels.filter { !$0.isSplash })
            }
            .listStyle(.sidebar)
            Divider()
            HStack {
                Image(systemName: "circle.fill")
                    .foregroundStyle(model.errorMessage == nil ? .green : .red)
                    .font(.caption2)
                Text(model.errorMessage == nil ? "oMLX local" : "Needs attention")
                    .font(.caption)
                    .foregroundStyle(.secondary)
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
                .help("Run local diagnostics")
            }
        }
    }

    @ViewBuilder
    private func modelSection(title: String, values: [ModelSummary]) -> some View {
        if !values.isEmpty {
            Section(title) {
                ForEach(values) { item in
                    ModelRow(model: item)
                        .tag(item.id)
                }
            }
        }
    }
}

private struct ModelRow: View {
    let model: ModelSummary

    var body: some View {
        HStack(spacing: 10) {
            ZStack {
                RoundedRectangle(cornerRadius: 6)
                    .fill(model.isSplash ? Color.teal.opacity(0.18) : Color.secondary.opacity(0.12))
                Image(systemName: model.isSplash ? "bolt.horizontal.circle" : "cpu")
                    .foregroundStyle(model.isSplash ? Color.teal : .secondary)
            }
            .frame(width: 30, height: 30)
            VStack(alignment: .leading, spacing: 2) {
                Text(model.displayName)
                    .font(.body)
                    .lineLimit(1)
                Text(model.loading ? "Loading" : model.loaded ? "Loaded" : model.format)
                    .font(.caption)
                    .foregroundStyle(model.loading ? .orange : model.loaded ? .green : .secondary)
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(model.displayName), \(model.loaded ? "loaded" : "not loaded")")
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
                model.loading ? "Loading" : model.loaded ? "Loaded" : "Idle",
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
                ("Engine", selected.engine),
                ("Format", selected.format),
                ("Architecture", selected.architecture),
                ("Path", selected.path),
            ])
            Divider()
            if let inspection = model.inspection {
                SectionHeader(title: "Capabilities", subtitle: inspection.fingerprint)
                HStack(alignment: .top, spacing: 24) {
                    CapabilityColumn(title: "Routed experts", summary: inspection.moe)
                    CapabilityColumn(title: "PLE table", summary: inspection.ple)
                }
                Divider()
                KeyValueGrid(items: [
                    ("Checkpoint bytes", inspection.checkpointBytes.readableBytes),
                    ("Expert store", inspection.expertBytes?.readableBytes ?? "Unknown"),
                    ("PLE table", inspection.pleBytes?.readableBytes ?? "Not applicable"),
                ])
            } else {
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

    var body: some View {
        VStack(alignment: .leading, spacing: 24) {
            SectionHeader(
                title: "Routed expert residency",
                subtitle: "Percent means resident, not offloaded"
            )
            Picker("Expert mode", selection: $model.expertMode) {
                ForEach(["Inherit", "Percentage", "Fixed", "Auto", "All resident"], id: \.self) {
                    Text($0)
                }
            }
            .pickerStyle(.segmented)
            .disabled(model.selectedModel?.isSplash != true)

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
            .disabled(model.selectedModel?.isSplash != true)

            if let inspection = model.inspection {
                Divider()
                SectionHeader(title: "Resolved preview", subtitle: "Requested and effective values remain separate")
                KeyValueGrid(items: [
                    ("Expert policy", "\(inspection.policy.expertEffective) from \(inspection.policy.expertSource)"),
                    ("Expert resident", inspection.policy.expertPercent.isEmpty ? "Managed by Splash" : "\(inspection.policy.expertPercent)%"),
                    ("PLE policy", "\(inspection.policy.pleEffective) from \(inspection.policy.pleSource)"),
                    ("Forwarded", inspection.policy.additions.isEmpty ? "No memory flags" : inspection.policy.additions.joined(separator: " ")),
                ])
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
                .disabled(model.selectedModel?.isSplash != true || model.busy)
                Text("Dry run reads headers and settings; it does not write state or load a model.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }
}

private struct RuntimeView: View {
    @ObservedObject var model: DashboardModel

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            SectionHeader(
                title: "Runtime evidence",
                subtitle: "Visible-window polling every 5 seconds; missing metrics stay unknown"
            )
            if let status = model.statusObject["status"] {
                JSONBlock(value: status)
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
                .disabled(model.selectedModel == nil)
            }
            if let inspection = model.inspection {
                Divider()
                KeyValueGrid(items: [
                    ("Expert source", inspection.policy.expertSource),
                    ("PLE source", inspection.policy.pleSource),
                    ("Forwarded flags", inspection.policy.additions.joined(separator: " ")),
                ])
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
                Button {
                    Task { await model.refreshModels() }
                } label: {
                    Label("Refresh oMLX", systemImage: "arrow.clockwise")
                }
            }
            if !model.doctorObject.isEmpty {
                JSONBlock(value: model.doctorObject)
            } else {
                Text("Run doctor to inspect the installed companion, CLI path, and loopback service state.")
                    .foregroundStyle(.secondary)
            }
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
