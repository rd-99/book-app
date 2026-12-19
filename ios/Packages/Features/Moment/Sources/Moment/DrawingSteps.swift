import Core
import DesignSystem
import SwiftUI

/// The steps of an image being drawn. They appear after a moment, so an image that was drawn
/// before, and is ready at once, doesn't flash them.
struct DrawingSteps: View {
    let stage: RenderStage

    @State private var isShown = false

    var body: some View {
        RenderStepList(steps: RenderStage.steps(at: stage))
            .padding(Spacing.xLarge)
            .opacity(isShown ? 1 : 0)
            .animation(.standard, value: isShown)
            .task {
                try? await Task.sleep(for: Self.delay)
                isShown = true
            }
    }

    private static let delay = Duration.milliseconds(300)
}

extension RenderStage {
    /// Every stage as a step: those before `current` done, and those after it still to come.
    static func steps(at current: RenderStage) -> [RenderStep] {
        let now = allCases.firstIndex(of: current) ?? 0
        return allCases.enumerated().map { index, stage in
            let state: RenderStep.State = index < now ? .done : index == now ? .active : .pending
            return RenderStep(id: stage.rawValue, title: stage.title, state: state)
        }
    }

    private var title: String {
        switch self {
        case .waiting: "Waiting for the artist"
        case .reading: "Reading the page"
        case .drawing: "Drawing the moment"
        }
    }
}
