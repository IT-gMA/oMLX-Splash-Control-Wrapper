import AppKit
import SwiftUI

enum SplashVisual {
    static let contentInset: CGFloat = 20
    static let sectionSpacing: CGFloat = 20
    static let rowSpacing: CGFloat = 10
    static let labelWidth: CGFloat = 180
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
    let items: [(String, String)]

    var body: some View {
        Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 20, verticalSpacing: 8) {
            ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                GridRow {
                    Text(item.0)
                        .foregroundStyle(.secondary)
                        .frame(minWidth: 120, alignment: .leading)
                    Text(item.1)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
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
