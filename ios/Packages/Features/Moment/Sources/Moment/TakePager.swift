import Core
import DesignSystem
import SwiftUI

/// The takes side by side, one to a page, with dots for where the reader is.
struct TakePager: View {
    let model: MomentModel
    /// Goes to the field for changing the image.
    let tryTweak: () -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    /// The page on screen. It follows `model.selection` one update later, because the scroll view
    /// can't go to a take that was only just added.
    @State private var page: MomentTake.ID?
    /// Whether the pages have been laid out, and the selected one shown. Until then the scroll view
    /// is on the first page, whatever the reader had selected.
    @State private var isLaidOut = false

    var body: some View {
        VStack(spacing: Spacing.medium) {
            ScrollView(.horizontal) {
                HStack(alignment: .top, spacing: 0) {
                    ForEach(model.takes) { take in
                        MomentCanvas(phase: take.phase, description: description(of: take)) {
                            model.tryAgain(take.id)
                        } tryTweak: {
                            tryTweak()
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
            .onScrollGeometryChange(for: Bool.self) {
                $0.contentSize.width > 0
            } action: { _, hasWidth in
                guard hasWidth, !isLaidOut else { return }
                isLaidOut = true
                page = model.selection
            }
            .scrollBounceBehavior(.basedOnSize, axes: .horizontal)
            // So an image pinched larger isn't cut off.
            .scrollClipDisabled()
            .zIndex(1)
            if model.takes.count > 1 {
                PageDots(count: model.takes.count, current: currentIndex) { model.selection = model.takes[$0].id }
            }
        }
        .onChange(of: model.selection) { _, selection in
            guard isLaidOut, page != selection else { return }
            let motion = Motion.standard.animation(reduceMotion: reduceMotion)
            withAnimation(motion) { page = selection }
        }
        .onChange(of: page) { _, page in if isLaidOut, let page { model.selection = page } }
    }

    private var currentIndex: Int { model.takes.firstIndex { $0.id == model.selection } ?? 0 }

    /// The server doesn't describe its images yet, so this says which moment it is.
    private func description(of take: MomentTake) -> String {
        let moment = model.place.map(\.label) ?? "this moment"
        let subject = take.tweak.map { "\(moment), changed to: \($0)" } ?? moment
        guard model.takes.count > 1 else { return "Illustration of \(subject)" }
        let number = (model.takes.firstIndex { $0.id == take.id } ?? 0) + 1
        return "Illustration \(number) of \(subject)"
    }
}
