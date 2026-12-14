import Foundation

struct SplashEligibility: Hashable, Sendable {
    enum State: String, Hashable, Sendable {
        case eligible
        case draftRequired = "draft_required"
        case ineligible
        case unknown
        case helper

        var label: String {
            switch self {
            case .eligible: return "Eligible"
            case .draftRequired: return "Needs DFlash2 draft"
            case .ineligible: return "Not eligible"
            case .unknown: return "Not verified"
            case .helper: return "Draft helper"
            }
        }
    }

    let state: State
    let reason: String
    let draftRepo: String?

    init?(_ value: Any?) {
        guard let object = value as? [String: Any],
              let state = object["state"] as? String,
              let reason = object["reason"] as? String else { return nil }
        self.state = State(rawValue: state) ?? .unknown
        self.reason = reason
        self.draftRepo = object["draft_repo"] as? String
    }
}

struct ModelSummary: Identifiable, Hashable, Sendable {
    let id: String
    let displayName: String
    let path: String
    let format: String
    let architecture: String
    let libraryFormat: String?
    let libraryArchitecture: String?
    let engine: String?
    let loaded: Bool
    let loadKnown: Bool
    let loading: Bool
    let isVirtual: Bool
    let splashEligibility: SplashEligibility?

    var isSplash: Bool { engine == "splash" }
    var isSplashEligible: Bool { !isVirtual && splashEligibility?.state == .eligible }
    var canInspectSplashPolicy: Bool { isSplash || isSplashEligible }
    var needsSavedSplashAssignment: Bool { !isSplash && (engine != nil || format != "gguf") }

    var huggingFaceRepositoryID: String? {
        let candidates = [displayName, id]
        return candidates.first { candidate in
            let parts = candidate.split(separator: "/", omittingEmptySubsequences: false)
            guard parts.count == 2, parts.allSatisfy({ !$0.isEmpty }) else { return false }
            let allowed = CharacterSet(charactersIn:
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
            )
            return parts.allSatisfy { part in
                part.unicodeScalars.allSatisfy { allowed.contains($0) }
            }
        }
    }

    var huggingFaceURL: URL? {
        huggingFaceRepositoryID.flatMap { URL(string: "https://huggingface.co/\($0)") }
    }

    var provider: String? {
        let qualifiedName = displayName.contains("/") ? displayName : id
        let parts = qualifiedName.split(separator: "/", maxSplits: 1)
        return parts.count == 2 ? String(parts[0]) : nil
    }

    static func parse(_ value: Any) -> ModelSummary? {
        guard let object = value as? [String: Any],
              let id = object["id"] as? String,
              !id.isEmpty else {
            return nil
        }
        let settings = object["settings"] as? [String: Any] ?? [:]
        let format = (object["model_format"] as? String) ?? "unknown"
        let architecture = (object["config_model_type"] as? String) ?? "unknown"
        // Older CLI payloads may emit the checkpoint format without a library label.
        let libraryFormat: String?
        switch ((object["library_format"] as? String) ?? format).lowercased() {
        case "mlx", "safetensors": libraryFormat = "MLX"
        case "gguf": libraryFormat = "GGUF"
        default: libraryFormat = nil
        }
        let architectureLabel = (object["architecture"] as? String ?? architecture)
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return ModelSummary(
            id: id,
            displayName: (object["display_name"] as? String) ?? id,
            path: (object["model_path"] as? String) ?? "",
            format: format,
            architecture: architecture,
            libraryFormat: libraryFormat,
            libraryArchitecture: architectureLabel.isEmpty || architectureLabel.lowercased() == "unknown" ? nil : architectureLabel,
            engine: settings["external_engine"] as? String,
            loaded: (object["loaded"] as? Bool) ?? false,
            loadKnown: object["loaded"] is Bool,
            loading: (object["is_loading"] as? Bool) ?? false,
            isVirtual: (object["virtual"] as? Bool) == true,
            splashEligibility: SplashEligibility(object["splash_eligibility"])
        )
    }
}

struct CapabilitySummary {
    let state: String
    let reason: String
    let evidence: [String]

    init(_ value: Any?) {
        let object = value as? [String: Any] ?? [:]
        state = (object["state"] as? String) ?? "unknown"
        reason = (object["reason"] as? String) ?? "No evidence available."
        evidence = object["evidence"] as? [String] ?? []
    }
}

struct SplashRuntimeOverrides: Equatable, Sendable {
    enum Field: String, CaseIterable, Sendable {
        case kvFormat = "kv_format"
        case stateFormat = "state_format"
        case activations
        case cachedStates = "cached_states"
        case anePrefill = "ane_prefill"

        var title: String {
            switch self {
            case .kvFormat: "KV cache format"
            case .stateFormat: "State format"
            case .activations: "Activation precision"
            case .cachedStates: "Cached states"
            case .anePrefill: "ANE prefill"
            }
        }

        var choices: [String] {
            switch self {
            case .kvFormat: ["auto", "bf16", "int8", "nvfp4"]
            case .stateFormat: ["auto", "fp32", "bf16"]
            case .activations: ["auto", "bf16", "engine-auto"]
            case .cachedStates: ["auto", "exact", "int8"]
            case .anePrefill: ["auto", "yes", "no"]
            }
        }

        static func label(_ value: String) -> String {
            switch value {
            case "engine-auto": "Splash Auto (eligible INT8)"
            case "auto", "exact", "yes", "no": value.capitalized
            default: value.uppercased()
            }
        }
    }

    private var explicit: [Field: String] = [:]

    init(_ value: Any? = nil) {
        let values = value as? [String: String] ?? [:]
        for field in Field.allCases {
            if let value = values[field.rawValue] { self[field] = value }
        }
    }

    subscript(_ field: Field) -> String {
        get { explicit[field] ?? "auto" }
        set { explicit[field] = newValue != "auto" && field.choices.contains(newValue) ? newValue : nil }
    }

    func arguments(replacing saved: Self = .init()) -> [String] {
        Field.allCases.flatMap { field -> [String] in
            let value = self[field]
            guard value != "auto" || saved[field] != "auto" else { return [] }
            return ["--" + field.rawValue.replacingOccurrences(of: "_", with: "-"), value]
        }
    }

}

struct PolicySummary {
    let expertEffective: String
    let expertSource: String
    let expertPercent: String
    let residentBytes: Int64?
    let nonresidentBytes: Int64?
    let pleEffective: String
    let pleSource: String
    let additions: [String]
    let warnings: [String]

    init(_ value: Any?) {
        let object = value as? [String: Any] ?? [:]
        let expert = object["expert"] as? [String: Any] ?? [:]
        let ple = object["ple"] as? [String: Any] ?? [:]
        expertEffective = (expert["effective"] as? String) ?? "unknown"
        expertSource = (expert["source"] as? String) ?? "unknown"
        expertPercent = (expert["resident_percent"] as? String) ?? ""
        residentBytes = (expert["resident_bytes"] as? NSNumber)?.int64Value
        nonresidentBytes = (expert["nonresident_bytes"] as? NSNumber)?.int64Value
        pleEffective = (ple["effective"] as? String) ?? "unknown"
        pleSource = (ple["source"] as? String) ?? "unknown"
        additions = object["argument_additions"] as? [String] ?? []
        warnings = object["warnings"] as? [String] ?? []
    }
}

struct InspectionSummary {
    let fingerprint: String
    let path: String
    let format: String
    let architecture: String
    let checkpointBytes: Int64
    let expertBytes: Int64?
    let pleBytes: Int64?
    let moe: CapabilitySummary
    let ple: CapabilitySummary
    let policy: PolicySummary
    let runtimeArguments: [String]
    let runtimeOmissions: [String]
    let runtimeNVFP4Supported: Bool

    static func parse(_ object: [String: Any]) -> InspectionSummary? {
        guard let metadata = object["metadata"] as? [String: Any],
              let policy = object["policy"] as? [String: Any] else {
            return nil
        }
        let checkpointBytes = (metadata["checkpoint_bytes"] as? NSNumber)?.int64Value ?? 0
        return InspectionSummary(
            fingerprint: (metadata["fingerprint"] as? String) ?? "",
            path: (metadata["checkpoint_path"] as? String) ?? "",
            format: (metadata["format"] as? String) ?? "unknown",
            architecture: (metadata["architecture"] as? String) ?? "unknown",
            checkpointBytes: checkpointBytes,
            expertBytes: (metadata["routed_expert_bytes"] as? NSNumber)?.int64Value,
            pleBytes: (metadata["ple_table_bytes"] as? NSNumber)?.int64Value,
            moe: CapabilitySummary(metadata["moe"]),
            ple: CapabilitySummary(metadata["ple"]),
            policy: PolicySummary(policy),
            runtimeArguments: object["runtime_arguments"] as? [String] ?? [],
            runtimeOmissions: object["runtime_omissions"] as? [String] ?? [],
            runtimeNVFP4Supported: object["runtime_nvfp4_supported"] as? Bool == true
        )
    }
}

extension Int64 {
    var readableBytes: String {
        ByteCountFormatter.string(fromByteCount: self, countStyle: .binary)
    }
}
