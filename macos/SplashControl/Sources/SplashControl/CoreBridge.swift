import Foundation

struct CoreCommand: Equatable, Sendable {
    let arguments: [String]

    static func status() -> CoreCommand {
        CoreCommand(arguments: ["status", "--json"])
    }

    static func inspect(model: String) -> CoreCommand {
        CoreCommand(arguments: ["inspect", "--model", model, "--json"])
    }

    static func dryRun(model: String, expert: String?, ple: String?, runtimeArguments: [String] = []) -> CoreCommand {
        var arguments = ["serve", "--model", model, "--dry-run", "--json"]
        if let expert {
            arguments += ["--moe-ssd-offload", expert]
        }
        if ple == "on" {
            arguments.append("--ple-ssd-offload")
        } else if ple == "off" {
            arguments.append("--no-ple-ssd-offload")
        }
        return CoreCommand(arguments: arguments + runtimeArguments)
    }

    static func load(model: String, reload: Bool = false, assignSplash: Bool = false) -> CoreCommand {
        var arguments = [
            "serve",
            "--model",
            model,
            "--auto-activate",
            "--json",
        ]
        if assignSplash { arguments.append("--assign-splash") }
        if reload { arguments.append("--reload") }
        return CoreCommand(arguments: arguments)
    }

    static func unload(model: String) -> CoreCommand {
        CoreCommand(arguments: ["unload", "--model", model, "--stop-active", "--json"])
    }

    static func doctor() -> CoreCommand {
        CoreCommand(arguments: ["doctor", "--json"])
    }
}

struct CoreBridge: Sendable {
    let executableURL: URL

    static func locate() throws -> CoreBridge {
        let environment = ProcessInfo.processInfo.environment
        if let value = environment["SPLASH_CONTROL_CLI"], !value.isEmpty {
            return CoreBridge(executableURL: URL(fileURLWithPath: value))
        }
        if let bundled = Bundle.main.url(forResource: "omlx-splash", withExtension: nil),
           FileManager.default.isExecutableFile(atPath: bundled.path) {
            return CoreBridge(executableURL: bundled)
        }
        let home = FileManager.default.homeDirectoryForCurrentUser
        let installed = home
            .appendingPathComponent(".omlx/splash-control/bin/omlx-splash")
        if FileManager.default.isExecutableFile(atPath: installed.path) {
            return CoreBridge(executableURL: installed)
        }
        throw BridgeError.executableUnavailable
    }

    func run(_ command: CoreCommand) async throws -> [String: Any] {
        let data = try await execute(command.arguments)
        guard let object = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw BridgeError.invalidJSON
        }
        return object
    }

    func runWithoutJSON(_ arguments: [String]) async throws {
        _ = try await execute(arguments)
    }

    static func shellWord(_ word: String) -> String {
        "'" + word.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    func commandText(_ command: CoreCommand) -> String {
        ([executableURL.path] + command.arguments).map(Self.shellWord).joined(separator: " ")
    }

    private func execute(_ arguments: [String]) async throws -> Data {
        let child = ChildProcess()
        return try await withTaskCancellationHandler {
            let data = try await withCheckedThrowingContinuation { (result: CheckedContinuation<Data, Error>) in
                DispatchQueue.global(qos: .userInitiated).async {
                    do {
                        guard FileManager.default.isExecutableFile(atPath: executableURL.path) else {
                            throw BridgeError.executableUnavailable
                        }
                        let process = Process()
                        let output = Pipe()
                        process.executableURL = executableURL
                        process.arguments = arguments
                        process.standardOutput = output
                        process.standardError = output
                        process.standardInput = FileHandle.nullDevice
                        try child.start(process)
                        let data = output.fileHandleForReading.readDataToEndOfFile()
                        process.waitUntilExit()
                        if process.terminationStatus != 0 {
                            let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
                            let message = object?["message"] as? String ?? String(decoding: data.prefix(2048), as: UTF8.self)
                            if object?["code"] as? String == "other_models_present" {
                                let rows = object?["models"] as? [Any] ?? []
                                throw BridgeError.loadBlocked(message, rows.compactMap(ModelSummary.parse))
                            }
                            throw BridgeError.commandFailed(process.terminationStatus, message.isEmpty ? "Command failed." : message)
                        }
                        result.resume(returning: data)
                    } catch { result.resume(throwing: error) }
                }
            }
            try Task.checkCancellation()
            return data
        } onCancel: { child.cancel() }
    }

}

private final class ChildProcess: @unchecked Sendable {
    private let lock = NSLock()
    private var process: Process?
    private var cancelled = false

    func start(_ task: Process) throws {
        lock.lock()
        defer { lock.unlock() }
        guard !cancelled else { throw CancellationError() }
        try task.run()
        process = task
    }

    func cancel() {
        lock.lock()
        defer { lock.unlock() }
        cancelled = true
        if let process, process.isRunning { process.terminate() }
    }
}

enum BridgeError: Error, LocalizedError {
    case executableUnavailable
    case invalidJSON
    case commandFailed(Int32, String)
    case loadBlocked(String, [ModelSummary])

    var errorDescription: String? {
        switch self {
        case .executableUnavailable:
            return "The installed omlx-splash CLI is unavailable."
        case .invalidJSON:
            return "The Splash Control CLI returned invalid JSON."
        case let .commandFailed(_, message), let .loadBlocked(message, _):
            return message
        }
    }
}
