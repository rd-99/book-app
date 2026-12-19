import Core
import DesignSystem
import SwiftUI

/// The takes side by side, one to a page, with dots for where the reader is.
struct TakePager: View {
    let model: MomentModel

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// The page on screen. It follows `model.selection` one update later, because the scroll view
    /// can't go to a take that was only just added.
    @State private var page: MomentTake.ID?

    var body: some View {
        VStack(spacing: Spacing.medium) {
            ScrollView(.horizontal) {
                HStack(alignment: .top, spacing: 0) {
                    ForEach(model.takes) { take in
                        MomentCanvas(phase: take.phase, description: description(of: take)) {
                            model.tryAgain(take.id)
                        } imageShown: {
                            model.imageShown(take.id)
                        }
                        .padding(.horizontal, Spacing.large)
                        .containerRelativeFrame(.horizontal)
                    }
                }
                .scrollTargetLayout()
            }
            .scrollTargetBehavior(.paging)
            .scrollPosition(id: $page)
            .scrollIndicators(.hidden)
            .scrollBounceBehavior(.basedOnSize, axes: .horizontal)
            // So an image pinched larger isn't cut off.
            .scrollClipDisabled()
            .zIndex(1)
            if model.takes.count > 1 {
                PageDots(count: model.takes.count, current: currentIndex) { model.selection = model.takes[$0].id }
            }
        }
        .onChange(of: model.selection, initial: true) { _, selection in
            guard page != selection else { return }
            withAnimation(Motion.standard.animation(reduceMotion: reduceMotion)) { page = selection }
        }
        .onChange(of: page) { _, page in if let page { model.selection = page } }
    }

    private var currentIndex: Int { model.takes.firstIndex { $0.id == model.selection } ?? 0 }

    /// The server doesn't describe its images yet, so this says which moment it is.
    private func description(of take: MomentTake) -> String {
        let subject = model.place.map(\.label) ?? "this moment"
        guard model.takes.count > 1 else { return "Illustration of \(subject)" }
        return "Illustration \(take.id + 1) of \(subject)"
    }
}
