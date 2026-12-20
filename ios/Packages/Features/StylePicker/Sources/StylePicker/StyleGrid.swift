import Core
import DesignSystem
import Store
import SwiftData
import SwiftUI

/// The styles to pick one from: the built-in ones with a picture of each, then the reader's own.
struct StyleGrid: View {
    let selection: StyleID
    let select: (StyleID) -> Void

    @Query(sort: \CachedStyle.position) private var customStyles: [CachedStyle]
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        LazyVGrid(columns: columns, spacing: Spacing.large) {
            ForEach(ArtStyle.presets + customStyles.map(\.artStyle)) { style in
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
