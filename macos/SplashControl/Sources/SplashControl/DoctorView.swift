import SwiftUI

struct DoctorView: View {
    @ObservedObject var model: DashboardModel
    @Environment(\.dismiss) private var dismiss

    private var checks: [String: Any] {
        model.doctorObject["checks"] as? [String: Any] ?? [:]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Label("Splash Control Doctor", systemImage: "stethoscope")
                .font(.title2.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
            Text("Read-only checks for the local oMLX and Splash integration.")
                .foregroundStyle(.secondary)

            if model.doctorRunning {
                ProgressView("Checking local integration…")
                    .frame(maxWidth: .infinity, minHeight: 220)
            } else if let error = model.doctorError {
                ContentUnavailableView("Couldn’t run Doctor", systemImage: "exclamationmark.triangle",
                                       description: Text(error))
            } else if checks.isEmpty {
                ContentUnavailableView("No diagnostic results", systemImage: "stethoscope")
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        results
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .frame(height: 290)
            }

            Divider()
            HStack {
                Button("Run Again") { Task { await model.runDoctor() } }
                    .disabled(model.doctorRunning)
                Spacer()
                Button("Done") { dismiss() }
                    .keyboardShortcut(.defaultAction)
            }
        }
        .padding(24)
        .frame(width: 540)
    }

    private var results: some View {
        let config = check("config")
        let endpoint = check("omlx")
        let activation = check("wrapper_activation")
        let versions = check("installed_versions")
        let cli = check("official_cli")
        let registered = activation["configured_on_disk"] as? Bool
        let verified = activation["current_server_verified"] as? Bool
        let endpointAddress: String? = {
            guard let host = endpoint["host"] as? String, let port = endpoint["port"] as? Int else { return nil }
            let scheme = endpoint["scheme"] as? String ?? "http"
            return "\(scheme)://\(host.contains(":") ? "[\(host)]" : host):\(port)"
        }()

        return Group {
            row("Companion configuration", config["state"] as? String == "ok" ? "Readable" : "Unavailable",
                detail: config["error"] as? String)
            row("Local oMLX service", endpoint["state"] as? String == "ok" ? "Reachable" : "Unavailable",
                detail: endpointAddress ?? endpoint["error"] as? String)
            row("Splash wrapper", registered == true ? "Configured on disk" : registered == false ? "Not configured" : "Unknown",
                detail: verified == true ? "Verified for the running server."
                    : "Doctor did not verify that the running server uses this launcher.")
            row("oMLX version", versions["omlx"] as? String ?? "Not detected")
            row("Splash version", versions["splash"] as? String ?? "Not detected")
            row("Official oMLX CLI", cli["registered_commands_verified"] as? Bool == true ? "Commands verified" : "Commands not verified",
                detail: cli["path"] as? String)
        }
    }

    private func check(_ key: String) -> [String: Any] {
        checks[key] as? [String: Any] ?? [:]
    }

    private func row(_ title: String, _ status: String, detail: String? = nil) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(title).fontWeight(.medium)
                Spacer()
                Text(status).foregroundStyle(.secondary)
            }
            if let detail {
                Text(detail).font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
            }
        }
        .accessibilityElement(children: .combine)
    }
}
