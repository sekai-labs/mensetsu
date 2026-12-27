import SwiftUI

private func adaptiveColor(light: UIColor, dark: UIColor) -> Color {
    Color(UIColor { traits in
        traits.userInterfaceStyle == .dark ? dark : light
    })
}

private func rgb(_ red: CGFloat, _ green: CGFloat, _ blue: CGFloat) -> UIColor {
    UIColor(red: red / 255, green: green / 255, blue: blue / 255, alpha: 1)
}

public struct AppColors {
    /// Button/indicator fill. White content stays legible in both themes.
    public static let primary = Color(red: 37 / 255, green: 99 / 255, blue: 235 / 255)
    public static let primaryDark = Color(red: 29 / 255, green: 78 / 255, blue: 216 / 255)

    /// Text-safe accent for links, values and inline emphasis.
    public static let accent = adaptiveColor(
        light: rgb(37, 99, 235),
        dark: rgb(147, 180, 255)
    )

    public static let screenBackground = Color(UIColor.systemGroupedBackground)
    public static let cardBackground = Color(UIColor.secondarySystemGroupedBackground)
    public static let label = Color(UIColor.label)
    public static let secondaryLabel = Color(UIColor.secondaryLabel)
    public static let tertiaryLabel = Color(UIColor.tertiaryLabel)
    public static let separator = Color(UIColor.separator)

    public static let slate50 = adaptiveColor(light: rgb(248, 250, 252), dark: rgb(17, 24, 39))
    public static let slate100 = adaptiveColor(light: rgb(241, 245, 249), dark: rgb(31, 41, 55))
    public static let slate200 = adaptiveColor(light: rgb(226, 232, 240), dark: rgb(55, 65, 81))
    public static let slate400 = adaptiveColor(light: rgb(148, 163, 184), dark: rgb(148, 163, 184))
    public static let slate500 = adaptiveColor(light: rgb(100, 116, 139), dark: rgb(148, 163, 184))
    public static let slate600 = adaptiveColor(light: rgb(71, 85, 105), dark: rgb(203, 213, 225))
    public static let slate700 = adaptiveColor(light: rgb(51, 65, 85), dark: rgb(226, 232, 240))
    public static let slate900 = adaptiveColor(light: rgb(15, 23, 42), dark: rgb(248, 250, 252))

    public static let emerald = adaptiveColor(light: rgb(16, 185, 129), dark: rgb(52, 211, 153))
    public static let emeraldDark = adaptiveColor(light: rgb(4, 120, 87), dark: rgb(110, 231, 183))
    public static let emeraldLight = adaptiveColor(light: rgb(209, 250, 229), dark: rgb(6, 78, 59))

    public static let amberDark = adaptiveColor(light: rgb(180, 83, 9), dark: rgb(252, 211, 77))
    public static let amberLight = adaptiveColor(light: rgb(254, 243, 199), dark: rgb(120, 53, 15))

    public static let rose = adaptiveColor(light: rgb(225, 29, 72), dark: rgb(251, 113, 133))
    public static let roseDark = adaptiveColor(light: rgb(190, 18, 60), dark: rgb(252, 165, 165))
    public static let roseLight = adaptiveColor(light: rgb(255, 228, 230), dark: rgb(127, 29, 29))

    public static let paper = adaptiveColor(light: rgb(247, 246, 242), dark: rgb(15, 20, 30))
    public static let paperRaised = adaptiveColor(light: rgb(255, 255, 255), dark: rgb(22, 29, 43))
    public static let paperRecessed = adaptiveColor(light: rgb(239, 237, 231), dark: rgb(30, 39, 56))
    public static let rule = adaptiveColor(light: rgb(226, 224, 216), dark: rgb(37, 48, 69))
    public static let ink = adaptiveColor(light: rgb(17, 19, 24), dark: rgb(241, 245, 249))
    public static let inkSecondary = adaptiveColor(light: rgb(63, 68, 81), dark: rgb(203, 213, 225))
    public static let inkMuted = adaptiveColor(light: rgb(100, 106, 120), dark: rgb(148, 163, 184))

    public static let studioActive = adaptiveColor(light: rgb(232, 238, 253), dark: rgb(27, 43, 75))
    public static let studioBrand = adaptiveColor(light: rgb(29, 78, 216), dark: rgb(59, 130, 246))
    public static let studioGreen = adaptiveColor(light: rgb(21, 128, 61), dark: rgb(63, 192, 122))
    public static let studioGreenSoft = adaptiveColor(light: rgb(220, 252, 231), dark: rgb(23, 42, 29))

    public static let notebookTeal = adaptiveColor(light: rgb(29, 78, 216), dark: rgb(59, 130, 246))
    public static let notebookTealDeep = adaptiveColor(light: rgb(30, 64, 175), dark: rgb(191, 219, 254))
    public static let notebookTealSoft = adaptiveColor(light: rgb(232, 238, 253), dark: rgb(27, 43, 75))

    public static let notebookRust = adaptiveColor(light: rgb(199, 0, 24), dark: rgb(255, 101, 104))
    public static let notebookRustDeep = adaptiveColor(light: rgb(153, 27, 27), dark: rgb(254, 202, 202))
    public static let notebookRustSoft = adaptiveColor(light: rgb(254, 242, 242), dark: rgb(61, 24, 28))

    public static let notebookAmber = adaptiveColor(light: rgb(180, 83, 9), dark: rgb(251, 191, 36))
    public static let notebookAmberDeep = adaptiveColor(light: rgb(120, 53, 15), dark: rgb(254, 243, 199))
    public static let notebookAmberSoft = adaptiveColor(light: rgb(255, 251, 235), dark: rgb(56, 40, 11))

    public static let notebookNeutral = adaptiveColor(light: rgb(100, 106, 120), dark: rgb(148, 163, 184))
    public static let notebookNeutralSoft = adaptiveColor(light: rgb(239, 237, 231), dark: rgb(30, 39, 56))

    /// Status tones keep a text label next to the colour in every caller.
    public static func statusTone(for status: String) -> (foreground: Color, background: Color) {
        switch status.lowercased() {
        case "ready", "completed":
            return (notebookTealDeep, notebookTealSoft)
        case "failed":
            return (notebookRustDeep, notebookRustSoft)
        default:
            return (notebookAmberDeep, notebookAmberSoft)
        }
    }
}

/// Single-pixel register rule. Decorative, so assistive technology skips it.
public struct NotebookRule: View {
    public init() {}

    public var body: some View {
        Rectangle()
            .fill(AppColors.rule)
            .frame(height: 1)
            .accessibilityHidden(true)
    }
}

/// Small monospaced register label for indexes, provenance and timestamps.
public struct NotebookLabel: View {
    private let text: String
    private let color: Color

    public init(_ text: String, color: Color = AppColors.notebookTeal) {
        self.text = text
        self.color = color
    }

    public var body: some View {
        Text(text.uppercased())
            .font(.system(size: 10, weight: .semibold, design: .monospaced))
            .tracking(0.8)
            .foregroundColor(color)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// Numbered register heading used to separate evidence, readiness and actions.
public struct NotebookSectionHeader: View {
    private let index: String
    private let title: String
    private let meta: String?

    public init(_ index: String, _ title: String, meta: String? = nil) {
        self.index = index
        self.title = title
        self.meta = meta
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(index.uppercased())
                    .font(.system(size: 10, weight: .semibold, design: .monospaced))
                    .foregroundColor(AppColors.notebookTeal)

                Text(title)
                    .font(.system(size: 17, weight: .semibold))
                    .foregroundColor(AppColors.ink)

                Spacer(minLength: 8)

                if let meta = meta {
                    Text(meta.uppercased())
                        .font(.system(size: 10, weight: .medium, design: .monospaced))
                        .foregroundColor(AppColors.inkMuted)
                        .multilineTextAlignment(.trailing)
                }
            }

            NotebookRule()
        }
        .accessibilityElement(children: .combine)
    }
}

/// Compact status stamp. Always paired with a text label, never colour alone.
public struct NotebookStamp: View {
    private let text: String
    private let foreground: Color
    private let background: Color

    public init(text: String, foreground: Color, background: Color) {
        self.text = text
        self.foreground = foreground
        self.background = background
    }

    public var body: some View {
        Text(text.uppercased())
            .font(.system(size: 10, weight: .bold, design: .monospaced))
            .tracking(0.4)
            .foregroundColor(foreground)
            .padding(.horizontal, 6)
            .padding(.vertical, 4)
            .background(background)
            .cornerRadius(2)
    }
}

/// Web Studio hairline card: single 1pt border, 12pt radius, crisp panel background.
public struct StudioCard<Content: View>: View {
    private let background: Color
    private let border: Color
    private let content: () -> Content

    public init(
        background: Color = AppColors.paperRaised,
        border: Color = AppColors.rule,
        @ViewBuilder content: @escaping () -> Content
    ) {
        self.background = background
        self.border = border
        self.content = content
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            content()
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(background)
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .stroke(border, lineWidth: 1)
        )
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

/// Pill badge paired with text label.
public struct StudioPill: View {
    private let text: String
    private let foreground: Color
    private let background: Color

    public init(text: String, foreground: Color, background: Color) {
        self.text = text
        self.foreground = foreground
        self.background = background
    }

    public var body: some View {
        Text(text)
            .font(.system(size: 12, weight: .medium))
            .foregroundColor(foreground)
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(background)
            .clipShape(Capsule())
    }
}

public struct StudioSectionHeader: View {
    private let title: String
    private let meta: String?

    public init(_ title: String, meta: String? = nil) {
        self.title = title
        self.meta = meta
    }

    public var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(title)
                .font(.system(size: 16, weight: .semibold))
                .foregroundColor(AppColors.ink)
            Spacer(minLength: 8)
            if let meta = meta {
                Text(meta)
                    .font(.system(size: 12, weight: .medium))
                    .foregroundColor(AppColors.inkMuted)
            }
        }
    }
}
