import AppKit
import SwiftUI

struct ModelContextMenu: View {
    @ObservedObject var model: DashboardModel
    let target: ModelSummary
    let showSampling: (ModelSummary) -> Void

    var body: some View {
        if target.loaded {
            Button("Unload…", systemImage: "eject") {
                model.confirmation = .unload(target)
            }
            .disabled(!model.catalogAvailable || model.busy || target.loading || model.pendingUnloads.contains(target.id))
        } else {
            Button("Load…", systemImage: "play") {
                if !model.presentKnownBlockers(for: target) { model.confirmation = .load(target) }
            }
            .disabled(!model.canLoad(target.id))
        }
        Divider()
        Button("Preview Sampling Settings…", systemImage: "slider.horizontal.3") {
            showSampling(target)
        }
        .disabled(!model.catalogAvailable)
        Button("Refresh Model Information", systemImage: "arrow.clockwise") {
            Task {
                await model.refreshModels()
                guard model.eligibleModels.contains(where: { $0.id == target.id }) else { return }
                if model.selectedID == target.id {
                    await model.inspectSelected()
                } else {
                    model.selectedID = target.id
                }
            }
        }
        .disabled(model.busy)
        Button("Copy Run Command", systemImage: "doc.on.doc") {
            do {
                let bridge = try CoreBridge.locate()
                let command = CoreCommand.load(model: target.id, assignSplash: target.needsSavedSplashAssignment)
                let pasteboard = NSPasteboard.general
                pasteboard.clearContents()
                pasteboard.setString(bridge.commandText(command), forType: .string)
                model.feedback = "Run command copied for \(target.displayName)."
            } catch {
                model.errorMessage = error.localizedDescription
            }
        }
    }
}

struct SamplingPreview: View {
    let target: ModelSummary
    @Environment(\.dismiss) private var dismiss
    @State private var values: [String: String]?
    @State private var failure: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Sampling Settings").font(.title2.weight(.semibold))
            Text(target.displayName).foregroundStyle(.secondary)
            Text("Saved per-model overrides from oMLX. Read-only; omitted values follow oMLX defaults.")
                .foregroundStyle(.secondary)
            if let failure {
                Label(failure, systemImage: "exclamationmark.triangle")
            } else if let values {
                if values.isEmpty {
                    Text("No sampling overrides are saved for this model.").foregroundStyle(.secondary)
                } else {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 8) {
                            ForEach(values.keys.sorted(), id: \.self) { key in
                                LabeledContent(key.replacingOccurrences(of: "_", with: " ").capitalized,
                                               value: values[key] ?? "")
                            }
                        }
                    }
                    .frame(maxHeight: 260)
                }
            } else {
                ProgressView("Reading oMLX settings…")
            }
            Button("Done") { dismiss() }
                .keyboardShortcut(.defaultAction)
                .frame(maxWidth: .infinity, alignment: .trailing)
        }
        .padding(24)
        .frame(width: 460)
        .task {
            do {
                let result = try await CoreBridge.locate().run(
                    CoreCommand(arguments: ["sampling", "--model", target.id, "--json"])
                )
                guard result["model_id"] as? String == target.id,
                      let sampling = result["sampling"] as? [String: Any] else {
                    throw BridgeError.invalidJSON
                }
                values = sampling.compactMapValues { value in
                    guard let data = try? JSONSerialization.data(withJSONObject: value, options: .fragmentsAllowed)
                    else { return nil }
                    return String(data: data, encoding: .utf8)
                }
            } catch {
                if !Task.isCancelled { failure = error.localizedDescription }
            }
        }
    }
}
