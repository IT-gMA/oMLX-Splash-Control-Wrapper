import AppKit
import Foundation
import SwiftUI
import Testing
@testable import SplashControl

@MainActor
struct VisualSnapshotTests {
    @Test
    func mainViewsRenderAtConstrainedAndWideSizes() throws {
        let (model, defaults, suite) = try fixtureDashboard()
        defer { defaults.removePersistentDomain(forName: suite) }
        model.activeTab = "Overview"
        try render(
            ContentView(model: model, liveUpdates: false)
                .frame(width: 980, height: 640),
            name: "main-overview-model-actions",
            size: CGSize(width: 980, height: 640)
        )
        model.activeTab = "Memory"
        try render(
            ContentView(model: model, liveUpdates: false)
                .frame(width: 980, height: 640),
            name: "main-memory-minimum",
            size: CGSize(width: 980, height: 640)
        )
        try render(
            ContentView(model: model, liveUpdates: false)
                .frame(width: 1320, height: 800),
            name: "main-memory-wide",
            size: CGSize(width: 1320, height: 800),
            scheme: .dark
        )
        try render(
            ContentView(model: model, liveUpdates: false)
                .frame(width: 980, height: 640),
            name: "main-memory-actions-minimum",
            size: CGSize(width: 980, height: 640),
            scrollDetailToBottom: true
        )
    }

    @Test
    func settingsViewsRenderAtTheExistingSceneSize() throws {
        let (model, defaults, suite) = try fixtureDashboard()
        defer { defaults.removePersistentDomain(forName: suite) }
        try render(
            SettingsView(model: model, checkConnectionOnAppear: false),
            name: "settings-general",
            size: CGSize(width: 540, height: 440)
        )
        try render(
            EndpointSettingsView(model: model, checkOnAppear: false)
                .frame(width: 540, height: 440),
            name: "settings-connection",
            size: CGSize(width: 540, height: 440),
            scheme: .dark
        )
        try render(
            SettingsView(model: model, checkConnectionOnAppear: false),
            name: "settings-general-footer",
            size: CGSize(width: 540, height: 440),
            scrollDetailToBottom: true
        )
    }

    @Test
    func helpViewsRenderAtConstrainedAndWideSizes() throws {
        try render(
            HelpGuideView(initialTopicID: "memory", detectInstalledVersions: false)
                .frame(width: 720, height: 480),
            name: "help-memory-minimum",
            size: CGSize(width: 720, height: 480)
        )
        try render(
            HelpGuideView(initialTopicID: "memory", detectInstalledVersions: false)
                .frame(width: 900, height: 600),
            name: "help-memory-wide",
            size: CGSize(width: 900, height: 600),
            scheme: .dark
        )
    }

    private func fixtureDashboard() throws -> (DashboardModel, UserDefaults, String) {
        let suite = "local.splash-control.visual-tests.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        let model = DashboardModel(
            bridge: CoreBridge(executableURL: URL(fileURLWithPath: "/usr/bin/false")),
            defaults: defaults
        )
        let row = try #require(ModelSummary.parse([
            "id": "acme/Qwen4-35B-A3B-oQ4e-mtp-very-long-variant-name",
            "display_name": "Qwen4 35B A3B oQ4e MTP — long variant",
            "model_path": "/fixture/checkpoints/Qwen4-35B-A3B-oQ4e-mtp",
            "model_format": "safetensors",
            "library_format": "MLX",
            "architecture": "Qwen4",
            "config_model_type": "qwen4_moe_text",
            "settings": ["external_engine": "splash"],
            "loaded": false,
            "splash_eligibility": [
                "state": "eligible",
                "reason": "Fixture verdict",
            ],
        ]))
        model.applyCatalog(source: "omlx_discovery", rows: [row])
        model.activeTab = "Memory"
        model.expertMode = "Percentage"
        model.expertPercent = 70
        model.pleMode = "Enabled"
        model.inheritanceApproved = true
        model.runtimeOverrides[.kvFormat] = "nvfp4"
        model.runtimeOverrides[.activations] = "bf16"
        model.runtimeOverrides[.anePrefill] = "no"
        model.feedback = "Fixture values are ready to save for the next load."
        model.settingsFingerprint = "fixture-policy-fingerprint"
        model.inspection = InspectionSummary.parse([
            "metadata": [
                "fingerprint": "fixture-checkpoint-fingerprint",
                "checkpoint_path": "/fixture/checkpoints/Qwen4-35B-A3B-oQ4e-mtp",
                "format": "safetensors",
                "architecture": "qwen4_moe_text",
                "checkpoint_bytes": 26_843_545_600,
                "routed_expert_bytes": 18_119_393_280,
                "ple_table_bytes": 12_800_286_722,
                "moe": [
                    "state": "supported",
                    "reason": "Verified routed-expert tensors",
                    "evidence": ["fixture-experts"],
                ],
                "ple": [
                    "state": "supported",
                    "reason": "Verified PLE table",
                    "evidence": ["fixture-ple"],
                ],
            ],
            "policy": [
                "expert": [
                    "effective": "70%",
                    "source": "companion",
                    "resident_percent": "70",
                    "resident_bytes": 12_683_575_296,
                    "nonresident_bytes": 5_435_817_984,
                ],
                "ple": [
                    "effective": "auto",
                    "source": "companion",
                ],
                "argument_additions": [
                    "--expert-memory", "12683575296",
                    "--ple-memory", "auto",
                ],
                "warnings": ["Fixture estimate only; runtime residency is not proven."],
            ],
            "runtime_arguments": [
                "--kv-format", "nvfp4",
                "--activations", "bf16",
                "--disable-ane",
            ],
            "runtime_omissions": [],
            "runtime_nvfp4_supported": true,
        ])
        return (model, defaults, suite)
    }

    private func render<V: View>(
        _ content: V,
        name: String,
        size: CGSize,
        scheme: ColorScheme = .light,
        scrollDetailToBottom: Bool = false
    ) throws {
        let hosting = NSHostingView(rootView: content.preferredColorScheme(scheme))
        hosting.frame = NSRect(origin: .zero, size: size)
        hosting.wantsLayer = true
        hosting.layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor
        let window = NSWindow(
            contentRect: hosting.bounds,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        window.isReleasedWhenClosed = false
        defer {
            window.contentView = nil
            window.close()
        }
        window.appearance = NSAppearance(named: scheme == .dark ? .darkAqua : .aqua)
        hosting.appearance = window.appearance
        window.contentView = hosting
        hosting.layoutSubtreeIfNeeded()
        hosting.displayIfNeeded()
        window.displayIfNeeded()
        if scrollDetailToBottom {
            scrollRightmostViewToBottom(in: hosting)
            hosting.layoutSubtreeIfNeeded()
            hosting.displayIfNeeded()
            window.displayIfNeeded()
        }
        let bitmap = try #require(hosting.bitmapImageRepForCachingDisplay(in: hosting.bounds))
        hosting.cacheDisplay(in: hosting.bounds, to: bitmap)
        #expect(bitmap.pixelsWide > 0)
        #expect(bitmap.pixelsHigh > 0)

        guard let root = ProcessInfo.processInfo.environment["SPLASH_CONTROL_SNAPSHOT_DIR"],
              !root.isEmpty else {
            return
        }
        let directory = URL(fileURLWithPath: root, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let data = try #require(bitmap.representation(using: .png, properties: [:]))
        try data.write(to: directory.appendingPathComponent("\(name)-\(scheme).png"))
    }

    private func scrollRightmostViewToBottom(in root: NSView) {
        let candidates = scrollViews(in: root).map { view in
            (view, view.convert(view.bounds, to: root).minX)
        }
        guard let scroll = candidates.max(by: { $0.1 < $1.1 })?.0,
              let document = scroll.documentView else {
            return
        }
        let maxY = max(0, document.bounds.height - scroll.contentView.bounds.height)
        scroll.contentView.scroll(to: NSPoint(x: 0, y: maxY))
        scroll.reflectScrolledClipView(scroll.contentView)
    }

    private func scrollViews(in root: NSView) -> [NSScrollView] {
        var result: [NSScrollView] = []
        if let scroll = root as? NSScrollView {
            result.append(scroll)
        }
        for child in root.subviews {
            result += scrollViews(in: child)
        }
        return result
    }
}
