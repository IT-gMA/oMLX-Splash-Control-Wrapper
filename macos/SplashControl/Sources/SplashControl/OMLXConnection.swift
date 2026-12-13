import AppKit
import SwiftUI

enum OMLXGatewayState: String {
    case reachable
    case unreachable
    case unavailable
}

enum OMLXRecoveryAction: Equatable {
    case launch, start

    init?(state: OMLXGatewayState?, appRunning: Bool) {
        guard state != nil, state != .reachable else { return nil }
        if !appRunning {
            self = .launch
        } else if state == .unreachable {
            self = .start
        } else {
            return nil
        }
    }
}

struct OMLXGatewayReport {
    let state: OMLXGatewayState
    let endpoint: String?
    let lifecycleAllowed: Bool

    init(_ response: [String: Any]) {
        state = (response["state"] as? String).flatMap(OMLXGatewayState.init(rawValue:)) ?? .unavailable
        lifecycleAllowed = response["lifecycle_allowed"] as? Bool ?? (state != .unavailable)
        guard let address = response["endpoint"] as? [String: Any],
              let host = address["host"] as? String,
              let port = address["port"] as? Int,
              let scheme = address["scheme"] as? String else {
            endpoint = nil
            return
        }
        endpoint = "\(scheme)://\(host.contains(":") ? "[\(host)]" : host):\(port)"
    }
}

@MainActor
final class OMLXConnection: ObservableObject {
    private static let bundleID = "app.omlx"
    @Published private(set) var state: OMLXGatewayState?
    @Published private(set) var endpoint: String?
    @Published private(set) var appRunning = false
    @Published private(set) var isStarting = false
    @Published private(set) var error: String?
    private var lifecycleAllowed = false
    private var appURL: URL? {
        NSRunningApplication.runningApplications(withBundleIdentifier: Self.bundleID)
            .first?.bundleURL ?? NSWorkspace.shared.urlForApplication(withBundleIdentifier: Self.bundleID)
    }

    private var recoveryAction: OMLXRecoveryAction? {
        guard lifecycleAllowed else { return nil }
        return OMLXRecoveryAction(state: state, appRunning: appRunning)
    }

    var canRecover: Bool { !isStarting && recoveryAction != nil && appURL != nil }

    var action: String { appRunning ? "Start oMLX Server" : "Launch oMLX" }

    func title(catalogAvailable: Bool) -> String {
        if isStarting { return "Connecting to oMLX…" }
        if catalogAvailable { return "oMLX online" }
        switch state {
        case .reachable: return "oMLX catalog unavailable"
        case .unreachable: return appRunning ? "oMLX server offline" : "oMLX app not running"
        case .unavailable: return appRunning ? "oMLX connection unavailable" : "oMLX app not running"
        case nil: return "Checking oMLX…"
        }
    }

    var description: String {
        if let error { return error }
        let address = endpoint.map { " at \($0)" } ?? ""
        switch state {
        case .reachable:
            return "The local gateway is reachable\(address), but the model catalog could not be read."
        case .unreachable:
            return appRunning ? "The app is open, but the local gateway is not responding\(address)."
                : "The local gateway is not responding\(address). Launch oMLX to reconnect."
        case .unavailable:
            return appURL == nil ? "The oMLX app or its connection settings could not be found."
                : "The companion could not verify the local gateway. Run Doctor for details."
        case nil:
            return "Reading the local gateway address from oMLX settings."
        }
    }

    func monitor(_ model: DashboardModel) async {
        while !Task.isCancelled {
            if !isStarting {
                let previous = state
                let report = await queryGateway()
                guard !Task.isCancelled else { return }
                if !isStarting {
                    apply(report)
                    model.lifecycleEndpointAllowed = report.lifecycleAllowed
                    if state != .reachable, model.catalogAvailable {
                        model.invalidateCatalog()
                    } else if state == .reachable, previous != .reachable,
                              !model.awaitingManualCatalogRefresh, !model.catalogAvailable, !model.busy {
                        await model.refreshModels()
                    }
                }
            }
            do {
                try await Task.sleep(for: .seconds(5))
            } catch {
                return
            }
        }
    }

    func recover(_ model: DashboardModel) async {
        guard !isStarting else { return }
        isStarting = true
        error = nil
        defer { isStarting = false }
        do {
            let initial = await queryGateway()
            try Task.checkCancellation()
            apply(initial)
            if state != .reachable {
                guard let appURL else { throw RecoveryError.appMissing }
                switch recoveryAction {
                case .start:
                    try await startGateway(in: appURL)
                case .launch:
                    let configuration = NSWorkspace.OpenConfiguration()
                    configuration.activates = false
                    _ = try await NSWorkspace.shared.openApplication(at: appURL, configuration: configuration)
                case nil:
                    throw RecoveryError.unverifiedEndpoint
                }
            }
            let clock = ContinuousClock()
            let deadline = clock.now + .seconds(25)
            while clock.now < deadline {
                let report = await queryGateway()
                try Task.checkCancellation()
                apply(report)
                if state == .reachable {
                    await model.refreshModels()
                    if model.catalogAvailable { return }
                }
                try await Task.sleep(for: .seconds(1))
            }
            throw RecoveryError.notReady(appRunning: appRunning, state: state)
        } catch is CancellationError {
            return
        } catch {
            self.error = error.localizedDescription
        }
    }

    private func queryGateway() async -> OMLXGatewayReport {
        do {
            let response = try await CoreBridge.locate().run(CoreCommand(arguments: ["connection", "--json"]))
            return OMLXGatewayReport(response)
        } catch {
            return OMLXGatewayReport([:])
        }
    }

    private func apply(_ report: OMLXGatewayReport) {
        state = report.state
        lifecycleAllowed = report.lifecycleAllowed
        endpoint = report.endpoint
        appRunning = !NSRunningApplication.runningApplications(withBundleIdentifier: Self.bundleID).isEmpty
    }

    private func startGateway(in app: URL) async throws {
        let executable = app.appendingPathComponent("Contents/MacOS/omlx-cli")
        guard FileManager.default.isExecutableFile(atPath: executable.path) else {
            throw RecoveryError.cliMissing
        }
        try await withThrowingTaskGroup(of: Void.self) { group in
            group.addTask {
                try await CoreBridge(executableURL: executable)
                    .runWithoutJSON(["start", "--timeout", "15", "--no-wait"])
            }
            group.addTask {
                try await Task.sleep(for: .seconds(20))
                throw RecoveryError.startTimedOut
            }
            defer { group.cancelAll() }
            try await group.next()
        }
    }

    private enum RecoveryError: LocalizedError {
        case appMissing, cliMissing, unverifiedEndpoint, startTimedOut
        case notReady(appRunning: Bool, state: OMLXGatewayState?)

        var errorDescription: String? {
            switch self {
            case .appMissing: return "The installed oMLX app could not be located."
            case .cliMissing: return "The official oMLX lifecycle CLI could not be located."
            case .unverifiedEndpoint: return "The local gateway settings could not be verified. Run Doctor for details."
            case .startTimedOut: return "The official oMLX start command did not respond in time."
            case .notReady(_, .reachable):
                return "The gateway is reachable, but its model catalog is not ready. Try Refresh or run Doctor."
            case .notReady(true, _):
                return "oMLX is open, but the server did not become ready. Try Start oMLX Server or run Doctor."
            case .notReady:
                return "oMLX did not become ready. Try launching it again or run Doctor."
            }
        }
    }
}
