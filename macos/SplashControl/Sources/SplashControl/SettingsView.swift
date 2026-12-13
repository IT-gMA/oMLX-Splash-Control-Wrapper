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

    var body: some View {
        Form {
            Section("Model library") {
                Picker("Sort models by name", selection: $model.modelNameAscending) {
                    Text("A to Z").tag(true)
                    Text("Z to A").tag(false)
                }
                .pickerStyle(.segmented)
                Toggle("Refresh library automatically on launch", isOn: $model.autoRefreshOnLaunch)
                Text("When off, the library starts empty and Refresh loads the live catalog.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("Inspector") {
                Picker("Runtime polling interval", selection: $model.runtimePollSeconds) {
                    ForEach(AppPreferences.runtimePollOptions, id: \.self) { seconds in
                        Text("\(seconds) seconds").tag(seconds)
                    }
                }
                Text("Runtime status refreshes only while the Runtime tab is visible and the app is active.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Toggle("Reopen the last inspector tab", isOn: $model.reopenLastTab)
                Text("Restores the tab you were viewing when the app last closed, instead of always opening Overview.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("Lifecycle") {
                Toggle("Confirm before loading a model", isOn: $model.confirmBeforeLoad)
                Text("Saving a Splash assignment, saving unsaved Memory settings before Load, and unloading a model always require confirmation.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("Keyboard shortcuts") {
                LabeledContent("Settings", value: "⌘,")
                LabeledContent("Splash Control Help", value: "⌘⌥H")
                LabeledContent("Refresh Splash Control", value: "⌘R")
            }
        }
        .formStyle(.grouped)
        .frame(width: 520)
        .padding(12)
    }
}
