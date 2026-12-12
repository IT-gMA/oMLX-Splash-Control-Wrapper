import Foundation

struct ModelSummary: Identifiable, Hashable {
    let id: String
    let displayName: String
    let path: String
    let format: String
    let architecture: String
    let engine: String
    let loaded: Bool
    let loadKnown: Bool
    let loading: Bool

    var isSplash: Bool { engine == "splash" }

    static func parse(_ value: Any) -> ModelSummary? {
        guard let object = value as? [String: Any],
              let id = object["id"] as? String,
              !id.isEmpty else {
            return nil
        }
        let settings = object["settings"] as? [String: Any] ?? [:]
        return ModelSummary(
            id: id,
            displayName: (object["display_name"] as? String) ?? id,
            path: (object["model_path"] as? String) ?? "",
            format: (object["model_format"] as? String) ?? "unknown",
            architecture: (object["config_model_type"] as? String) ?? "unknown",
            engine: (settings["external_engine"] as? String) ?? "native",
            loaded: (object["loaded"] as? Bool) ?? false,
            loadKnown: object["loaded"] is Bool,
            loading: (object["is_loading"] as? Bool) ?? false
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
    let requestedContext: Int?
    let format: String
    let architecture: String
    let checkpointBytes: Int64
    let expertBytes: Int64?
    let pleBytes: Int64?
    let moe: CapabilitySummary
    let ple: CapabilitySummary
    let policy: PolicySummary

    static func parse(_ object: [String: Any]) -> InspectionSummary? {
        guard let metadata = object["metadata"] as? [String: Any],
              let policy = object["policy"] as? [String: Any] else {
            return nil
        }
        let model = object["model"] as? [String: Any]
        let settings = model?["settings"] as? [String: Any]
        let checkpointBytes = (metadata["checkpoint_bytes"] as? NSNumber)?.int64Value ?? 0
        return InspectionSummary(
            fingerprint: (metadata["fingerprint"] as? String) ?? "",
            path: (metadata["checkpoint_path"] as? String) ?? "",
            requestedContext: settings?["max_context_window"] as? Int,
            format: (metadata["format"] as? String) ?? "unknown",
            architecture: (metadata["architecture"] as? String) ?? "unknown",
            checkpointBytes: checkpointBytes,
            expertBytes: (metadata["routed_expert_bytes"] as? NSNumber)?.int64Value,
            pleBytes: (metadata["ple_table_bytes"] as? NSNumber)?.int64Value,
            moe: CapabilitySummary(metadata["moe"]),
            ple: CapabilitySummary(metadata["ple"]),
            policy: PolicySummary(policy)
        )
    }
}

extension Int64 {
    var readableBytes: String {
        ByteCountFormatter.string(fromByteCount: self, countStyle: .binary)
    }
}
