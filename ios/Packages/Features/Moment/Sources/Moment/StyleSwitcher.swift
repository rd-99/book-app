import Core
import DesignSystem
import Store
import SwiftData
import SwiftUI

/// The styles in a row to pick one from, the reader's own last, scrolled to the one in use.
struct StyleSwitcher: View {
    /// Nil until it's known.
    let selection: StyleID?
    let isAvailable: (StyleID) -> Bool
    let choose: (StyleID) -> Void

    @Query(sort: \CachedStyle.position) private var customStyles: [CachedStyle]
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var position = ScrollPosition(idType: StyleID.self)
    /// Whether the row has been laid out. It can't be scrolled before.
    @State private var isLaidOut = false

    var body: some View {
        ScrollView(.horizontal) {
            HStack(spacing: Spacing.small) {
                ForEach(ArtStyle.presets + customStyles.map(\.artStyle)) { style in
                    StyleChip(style.name, isSelected: style.id == selection) { choose(style.id) }
                        .disabled(!isAvailable(style.id))
                }
            }
            .scrollTargetLayout()
            // Not `contentMargins`: the scroll view applies those after it's been laid out, which
            // undoes the first scroll.
            .padding(.horizontal, Spacing.large)
        }
        .scrollIndicators(.hidden)
        .scrollPosition($position, anchor: .center)
        .onScrollGeometryChange(for: Bool.self) {
            $0.contentSize.width > 0
        } action: { _, hasWidth in
            isLaidOut = hasWidth
            scrollToSelection(animated: false)
        }
        .onChange(of: selection) { scrollToSelection(animated: true) }
        .sensoryFeedback(.selection, trigger: selection)
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Style")
    }

    private func scrollToSelection(animated: Bool) {
        guard isLaidOut, let selection else { return }
        let motion = Motion.standard.animation(reduceMotion: reduceMotion)
        withAnimation(animated ? motion : nil) { position.scrollTo(id: selection, anchor: .center) }
    }
}
