import Core
import DesignSystem
import SwiftUI

/// The styles with a picture of each, to pick one from.
struct StyleGrid: View {
    let selection: StyleID
    let select: (StyleID) -> Void

    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        LazyVGrid(columns: columns, spacing: Spacing.large) {
            ForEach(ArtStyle.presets) { style in
                StyleCard(style: style, isSelected: style.id == selection) { select(style.id) }
            }
        }
        .sensoryFeedback(.selection, trigger: selection)
    }

    /// One column at the largest text sizes, or the names would break mid-word.
    private var columns: [GridItem] {
        Array(
            repeating: GridItem(.flexible(), spacing: Spacing.large, alignment: .top),
            count: typeSize.isAccessibilitySize ? 1 : 2)
    }
}
