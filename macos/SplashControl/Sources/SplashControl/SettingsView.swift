import SwiftUI

enum AppPreferences {
    static let sortAscendingKey = "library.sortAscending"
    static let runtimePollKey = "runtime.pollSeconds"
    static let autoRefreshKey = "library.autoRefreshOnLaunch"
    static let confirmLoadKey = "lifecycle.confirmBeforeLoad"
    static let reopenTabKey = "inspector.reopenLastTab"
    static let lastTabKey = "inspector.lastTab"

    static let defaultInspectorTab = "Overview"
    static let inspectorTabs = [defaultInspectorTab, "Memory", "Runtime", "Launch CLI", "Integration"]
    static let defaultRuntimePoll = 5
    static let runtimePollOptions = [2, 5, 10, 30]

    static func clampedRuntimePoll(_ value: Int) -> Int {
        runtimePollOptions.contains(value) ? value : defaultRuntimePoll
    }
}

struct SettingsView: View {
    @ObservedObject var model: DashboardModel
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        TabView {
            ScrollView {
                general
                    .padding(16)
            }
            .tabItem { Label("General", systemImage: "gearshape") }

            ScrollView {
                EndpointSettingsView(model: model)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16)
            }
            .tabItem { Label("Connection", systemImage: "network") }
        }
        .padding(12)
        .frame(width: 540, height: 440)
    }

    private var general: some View {
        VStack(alignment: .leading, spacing: 14) {
            GroupBox("Model library") {
                VStack(alignment: .leading, spacing: 8) {
                    LabeledContent("Sort models by name") {
                        Picker("Sort models by name", selection: $model.modelNameAscending) {
                            Text("A to Z").tag(true)
                            Text("Z to A").tag(false)
                        }
                        .labelsHidden()
                        .pickerStyle(.segmented)
                        .fixedSize()
                    }
                    Toggle("Refresh library automatically on launch", isOn: $model.autoRefreshOnLaunch)
                    Text("When off, use Refresh (⌘R) to load the catalog.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }

            GroupBox("Inspector") {
                VStack(alignment: .leading, spacing: 8) {
                    LabeledContent("Runtime polling interval") {
                        Picker("Runtime polling interval", selection: $model.runtimePollSeconds) {
                            ForEach(AppPreferences.runtimePollOptions, id: \.self) { seconds in
                                Text("\(seconds) seconds").tag(seconds)
                            }
                        }
                        .labelsHidden()
                        .fixedSize()
                    }
                    Text("Runtime refreshes only while its tab is visible and the app is active.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Toggle("Reopen the last inspector tab", isOn: $model.reopenLastTab)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }

            GroupBox("Lifecycle") {
                VStack(alignment: .leading, spacing: 8) {
                    Toggle("Confirm before loading a model", isOn: $model.confirmBeforeLoad)
                    Text("Saving a Splash assignment or unsaved Memory settings, and unloading a model, still require confirmation.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }

            HStack(spacing: 8) {
                Text("Settings ⌘, · Refresh ⌘R")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Button("Open Help", systemImage: "questionmark.circle") {
                    openWindow(id: "help")
                }
                .help("Open Splash Control Help (⌘⌥H)")
            }
        }
        .toggleStyle(.switch)
    }
}
