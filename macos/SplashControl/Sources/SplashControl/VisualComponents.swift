import AppKit
import SwiftUI

enum SplashVisual {
    static let contentInset: CGFloat = 20
    static let sectionSpacing: CGFloat = 20
    static let rowSpacing: CGFloat = 10
    static let labelWidth: CGFloat = 180
}

struct KeyValueItem {
    enum Action {
        case copy
        case openModelFolder
    }

    let label: String
    let value: String
    let action: Action?

    init(_ label: String, _ value: String, action: Action? = nil) {
        self.label = label
        self.value = value
        self.action = action
    }
}

struct SectionHeader: View {
    let title: String
    let subtitle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title)
                .font(.headline)
                .accessibilityAddTraits(.isHeader)
            Text(subtitle)
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

struct StatusPill: View {
    let text: String
    var systemImage: String?

    var body: some View {
        if let systemImage {
            Label(text.capitalized, systemImage: systemImage)
                .font(.caption.weight(.medium))
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(.quaternary, in: Capsule())
        } else {
            Text(text.capitalized)
                .font(.caption.weight(.medium))
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(.quaternary, in: Capsule())
        }
    }
}

struct AlignedControlRow<Control: View>: View {
    let title: String
    let detail: String?
    let labelWidth: CGFloat
    @ViewBuilder let control: Control

    init(
        _ title: String,
        detail: String? = nil,
        labelWidth: CGFloat = SplashVisual.labelWidth,
        @ViewBuilder control: () -> Control
    ) {
        self.title = title
        self.detail = detail
        self.labelWidth = labelWidth
        self.control = control()
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 20) {
            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(.callout.weight(.medium))
                if let detail {
                    Text(detail)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .frame(width: labelWidth, alignment: .leading)

            control
                .frame(maxWidth: .infinity, alignment: .trailing)
        }
    }
}

enum InlineNoticeTone {
    case information
    case warning
    case success

    var color: Color {
        switch self {
        case .information: .accentColor
        case .warning: .orange
        case .success: .green
        }
    }

    var systemImage: String {
        switch self {
        case .information: "info.circle"
        case .warning: "exclamationmark.triangle"
        case .success: "checkmark.circle"
        }
    }
}

struct InlineNotice: View {
    let text: String
    let tone: InlineNoticeTone

    var body: some View {
        Label(text, systemImage: tone.systemImage)
            .font(.callout)
            .foregroundStyle(tone.color)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12)
            .padding(.vertical, 9)
            .background(tone.color.opacity(0.08), in: RoundedRectangle(cornerRadius: 7))
            .accessibilityElement(children: .combine)
    }
}

struct KeyValueGrid: View {
    let items: [KeyValueItem]
    let reportError: (String) -> Void

    init(items: [(String, String)]) {
        self.items = items.map { KeyValueItem($0.0, $0.1) }
        reportError = { _ in }
    }

    init(items: [KeyValueItem], reportError: @escaping (String) -> Void) {
        self.items = items
        self.reportError = reportError
    }

    var body: some View {
        Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 20, verticalSpacing: 8) {
            ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                GridRow {
                    Text(item.label)
                        .foregroundStyle(.secondary)
                        .frame(minWidth: 120, alignment: .leading)
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text(item.value)
                            .textSelection(.enabled)
                            .fixedSize(horizontal: false, vertical: true)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        if let action = item.action {
                            KeyValueActionButton(
                                item: item,
                                action: action,
                                reportError: reportError
                            )
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct KeyValueActionButton: View {
    let item: KeyValueItem
    let action: KeyValueItem.Action
    let reportError: (String) -> Void
    @State private var copied = false

    var body: some View {
        Button {
            performAction()
        } label: {
            Image(systemName: symbol)
                .frame(width: 18, height: 18)
                .foregroundStyle(copied ? .green : .secondary)
        }
        .buttonStyle(.borderless)
        .accessibilityLabel(accessibilityLabel)
        .help(helpText)
    }

    private var symbol: String {
        if copied { return "checkmark.circle.fill" }
        switch action {
        case .copy: return "doc.on.doc"
        case .openModelFolder: return "folder"
        }
    }

    private var accessibilityLabel: String {
        if copied { return "Copied \(item.label)" }
        switch action {
        case .copy: return "Copy \(item.label)"
        case .openModelFolder: return "Open model folder in Finder"
        }
    }

    private var helpText: String {
        if copied { return "Copied to clipboard" }
        switch action {
        case .copy: return "Copy \(item.value)"
        case .openModelFolder: return "Open model folder in Finder"
        }
    }

    private func performAction() {
        switch action {
        case .copy:
            guard ModelDetailActions.copy(item.value) else {
                reportError("Could not copy the \(item.label.lowercased()).")
                return
            }
            copied = true
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(1.5))
                copied = false
            }
        case .openModelFolder:
            guard ModelDetailActions.openModelFolder(at: item.value) else {
                reportError("The model folder is unavailable at \(item.value). Refresh the model information and try again.")
                return
            }
        }
    }
}

struct MonospacedTextBlock: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.system(.body, design: .monospaced))
            .textSelection(.enabled)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(Color(nsColor: .textBackgroundColor))
            .overlay {
                RoundedRectangle(cornerRadius: 6)
                    .stroke(Color(nsColor: .separatorColor), lineWidth: 1)
            }
    }
}
