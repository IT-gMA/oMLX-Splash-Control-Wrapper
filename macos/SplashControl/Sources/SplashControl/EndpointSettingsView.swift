import AppKit
import SwiftUI

struct EndpointSettingsView: View {
    @ObservedObject var model: DashboardModel
    @State private var host = "127.0.0.1"
    @State private var port = "8000"
    @State private var report: [String: Any] = [:]
    @State private var busy = false
    @State private var errorMessage: String?

    private var trimmedHost: String {
        host.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }

    private var validOverride: Bool {
        ["localhost", "127.0.0.1", "::1"].contains(trimmedHost)
            && (Int(port.trimmingCharacters(in: .whitespacesAndNewlines))
                .map { (1...65535).contains($0) } ?? false)
    }

    private var effectiveAddress: String? { address("endpoint") }
    private var hasOverride: Bool {
        report["override_present"] as? Bool == true || report["override"] is [String: Any]
    }
    private var status: String {
        switch report["state"] as? String {
        case "reachable": return "Reachable"
        case "unreachable": return "Not responding"
        default: return report.isEmpty ? "Not checked" : "Unavailable"
        }
    }
    private var statusSymbol: String {
        switch report["state"] as? String {
        case "reachable": return "checkmark.circle.fill"
        case "unreachable": return "exclamationmark.circle.fill"
        default: return "questionmark.circle.fill"
        }
    }
    private var statusColor: Color {
        switch report["state"] as? String {
        case "reachable": return .green
        case "unreachable": return .orange
        default: return .secondary
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            LabeledContent("Detected in oMLX", value: address("configured_endpoint") ?? "Unavailable")
            LabeledContent(hasOverride ? "Wrapper address (manual)" : "Wrapper address (automatic)",
                           value: effectiveAddress ?? "Unavailable")
            LabeledContent("Connection") {
                Label(status, systemImage: statusSymbol)
                    .foregroundStyle(statusColor)
            }
            if errorMessage == nil, report["lifecycle_allowed"] as? Bool == false, hasOverride {
                Text("This address differs from the detected oMLX gateway. Lifecycle actions are disabled until they match.")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            }
            Divider()
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 5) {
                    Text("Host").font(.caption).foregroundStyle(.secondary)
                    TextField("127.0.0.1", text: $host)
                        .font(.system(.body, design: .monospaced))
                }
                VStack(alignment: .leading, spacing: 5) {
                    Text("Port").font(.caption).foregroundStyle(.secondary)
                    TextField("8000", text: $port)
                        .font(.system(.body, design: .monospaced))
                }
                .frame(width: 105)
            }
            .textFieldStyle(.roundedBorder)
            .disabled(busy)
            Text("Use localhost, 127.0.0.1, or ::1 and a port from 1 to 65535. This changes only Splash Control’s HTTP address, not where oMLX listens.")
                .font(.caption)
                .foregroundStyle(.secondary)
            HStack {
                Button("Apply Override", systemImage: "checkmark.circle") {
                    Task { await check(["--host", trimmedHost, "--port", port.trimmingCharacters(in: .whitespacesAndNewlines)]) }
                }
                .disabled(!validOverride || busy || model.busy)
                Button("Use Automatic", systemImage: "arrow.counterclockwise") {
                    Task { await check(["--reset"]) }
                }
                .disabled(!hasOverride || busy || model.busy)
            }
            HStack {
                Button("Check Connection", systemImage: "arrow.clockwise") { Task { await check() } }
                    .disabled(busy)
                Button("Copy Address", systemImage: "doc.on.doc") {
                    guard let effectiveAddress else { return }
                    let clipboard = NSPasteboard.general
                    clipboard.clearContents()
                    clipboard.setString(effectiveAddress, forType: .string)
                }
                .disabled(effectiveAddress == nil)
                if busy { ProgressView().controlSize(.small) }
            }
            if let errorMessage {
                Label(errorMessage, systemImage: "exclamationmark.triangle")
                    .font(.callout)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .task { await check() }
    }

    private func address(_ key: String) -> String? {
        guard let endpoint = report[key] as? [String: Any],
              let scheme = endpoint["scheme"] as? String,
              let host = endpoint["host"] as? String, let port = endpoint["port"] as? Int
        else { return nil }
        return "\(scheme)://\(host.contains(":") ? "[\(host)]" : host):\(port)"
    }

    private func check(_ options: [String] = []) async {
        guard !busy, options.isEmpty || !model.busy else { return }
        busy = true
        errorMessage = nil
        defer { busy = false }
        do {
            let response = try await CoreBridge.locate().run(
                CoreCommand(arguments: ["connection", "--json"] + options)
            )
            report = response
            let fields = (response["override"] as? [String: Any])
                ?? response["configured_endpoint"] as? [String: Any]
            host = fields?["host"] as? String ?? "127.0.0.1"
            port = String(fields?["port"] as? Int ?? 8000)
            model.lifecycleEndpointAllowed = response["lifecycle_allowed"] as? Bool ?? false
            errorMessage = response["override_error"] as? String
            if !options.isEmpty {
                model.invalidateCatalog()
                await model.refreshModels()
            }
        } catch {
            if !Task.isCancelled { errorMessage = error.localizedDescription }
        }
    }
}
