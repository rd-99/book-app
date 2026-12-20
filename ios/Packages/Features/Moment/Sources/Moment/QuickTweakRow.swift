import Core
import DesignSystem
import SwiftUI

/// One-tap changes to the image, in a row that scrolls. The one the image on screen was drawn with
/// has a checkmark.
struct QuickTweakRow: View {
    /// The Tweak of the image on screen, as the server keeps it.
    let current: String?
    /// Whether it floats over the screen, so it needs to be glass.
    let isFloating: Bool
    let choose: (Tweak) -> Void

    @Environment(\.isEnabled) private var isEnabled

    var body: some View {
        ScrollView(.horizontal) {
            HStack(spacing: Spacing.small) {
                ForEach(QuickTweak.allCases, id: \.self) { quick in
                    if let tweak = quick.tweak {
                        chip(quick, isCurrent: tweak.normalized == current) { choose(tweak) }
                    }
                }
            }
            .padding(.horizontal, Spacing.large)
        }
        .scrollIndicators(.hidden)
        .scrollClipDisabled()
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Quick changes")
    }

    private func chip(_ quick: QuickTweak, isCurrent: Bool, action: @escaping () -> Void) -> some View {
        let button = Button(action: action) {
            Label(quick.title, systemImage: isCurrent ? "checkmark" : quick.systemImage)
                .lineLimit(1)
                .fixedSize()
                .frame(minHeight: Spacing.xxLarge)
        }
        return Group {
            if isFloating {
                // Not the tint, which is hard to read when the glass is over a dark image.
                button.buttonStyle(.glass).foregroundStyle(isEnabled ? .primary : .tertiary)
            } else {
                button.buttonStyle(.bordered)
            }
        }
        .buttonBorderShape(.capsule)
        .accessibilityLabel(quick.title)
        .accessibilityIdentifier("tweak-\(quick.rawValue)")
        .accessibilityHint("Draws this moment again with the change")
        .accessibilityAddTraits(isCurrent ? .isSelected : [])
    }
}
