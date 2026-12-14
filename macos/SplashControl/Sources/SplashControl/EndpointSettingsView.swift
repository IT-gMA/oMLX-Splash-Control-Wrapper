import AppKit
import SwiftUI

struct EndpointSettingsView: View {
    private enum Operation {
        case status
        case override
    }

    @ObservedObject var model: DashboardModel
    let checkOnAppear: Bool
    @State private var host = "127.0.0.1"
    @State private var port = "8000"
    @State private var report: [String: Any] = [:]
    @State private var busy = false
    @State private var operation: Operation?
    @State private var errorMessage: String?
    @State private var errorOrigin: Operation?

    init(model: DashboardModel, checkOnAppear: Bool = true) {
        self.model = model
        self.checkOnAppear = checkOnAppear
    }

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
        Form {
            Section("Gateway status") {
                endpointRow("Detected in oMLX", value: address("configured_endpoint"))
                endpointRow(
                    hasOverride ? "Wrapper address (manual)" : "Wrapper address (automatic)",
                    value: effectiveAddress
                )
                LabeledContent("Connection") {
                    Label(status, systemImage: statusSymbol)
                        .foregroundStyle(statusColor)
                }
                if errorMessage == nil, report["lifecycle_allowed"] as? Bool == false, hasOverride {
                    InlineNotice(
                        text: "This address differs from the detected oMLX gateway. Lifecycle actions are disabled until they match.",
                        tone: .warning
                    )
                }
                HStack {
                    Button("Check Connection", systemImage: "arrow.clockwise") {
                        Task { await check() }
                    }
                    .disabled(busy)
                    Button("Copy Address", systemImage: "doc.on.doc") {
                        guard let effectiveAddress else { return }
                        let clipboard = NSPasteboard.general
                        clipboard.clearContents()
                        clipboard.setString(effectiveAddress, forType: .string)
                    }
                    .disabled(effectiveAddress == nil)
                    Spacer()
                    if operation == .status {
                        ProgressView("Checking…")
                            .controlSize(.small)
                    }
                }
                if let errorMessage, errorOrigin == .status {
                    InlineNotice(text: errorMessage, tone: .warning)
                }
            }

            Section("Manual loopback override") {
                LabeledContent("Host") {
                    TextField("", text: $host)
                        .font(.system(.body, design: .monospaced))
                        .textFieldStyle(.roundedBorder)
                        .frame(maxWidth: 210)
                        .accessibilityLabel("Host")
                }
                .disabled(busy)
                LabeledContent("Port") {
                    TextField("", text: $port)
                        .font(.system(.body, design: .monospaced))
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 92)
                        .accessibilityLabel("Port")
                }
                .disabled(busy)
                Text("Use localhost, 127.0.0.1, or ::1 and a port from 1 to 65535. This changes only Splash Control’s HTTP address, not where oMLX listens.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                if !validOverride {
                    InlineNotice(
                        text: "Enter an accepted loopback host and a port from 1 to 65535.",
                        tone: .warning
                    )
                }
                HStack {
                    Button("Apply Override", systemImage: "checkmark.circle") {
                        Task {
                            await check([
                                "--host",
                                trimmedHost,
                                "--port",
                                port.trimmingCharacters(in: .whitespacesAndNewlines),
                            ])
                        }
                    }
                    .disabled(!validOverride || busy || model.busy)
                    Button("Use Automatic", systemImage: "arrow.counterclockwise") {
                        Task { await check(["--reset"]) }
                    }
                    .disabled(!hasOverride || busy || model.busy)
                    Spacer()
                    if operation == .override {
                        Text("Updating…")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
                if let errorMessage, errorOrigin == .override {
                    InlineNotice(text: errorMessage, tone: .warning)
                }
            }
        }
        .formStyle(.grouped)
        .frame(maxWidth: .infinity, alignment: .leading)
        .task {
            guard checkOnAppear else { return }
            await check()
        }
    }

    private func endpointRow(_ title: String, value: String?) -> some View {
        LabeledContent(title) {
            Text(value ?? "Unavailable")
                .foregroundStyle(value == nil ? .secondary : .primary)
                .textSelection(.enabled)
                .multilineTextAlignment(.trailing)
                .frame(maxWidth: 270, alignment: .trailing)
                .fixedSize(horizontal: false, vertical: true)
        }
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
        operation = options.isEmpty ? .status : .override
        errorMessage = nil
        errorOrigin = nil
        defer {
            busy = false
            operation = nil
        }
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
            if errorMessage != nil { errorOrigin = .override }
            if !options.isEmpty {
                model.invalidateCatalog()
                await model.refreshModels()
            }
        } catch {
            if !Task.isCancelled {
                errorMessage = error.localizedDescription
                errorOrigin = options.isEmpty ? .status : .override
            }
        }
    }
}
