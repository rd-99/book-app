import SwiftUI

/// One step of drawing an image, e.g. "Reading the scene".
nonisolated public struct RenderStep: Identifiable, Hashable, Sendable {
    public enum State: Hashable, Sendable {
        case done, active, pending
    }

    public let id: String
    public let title: String
    public let state: State

    public init(id: String, title: String, state: State) {
        self.id = id
        self.title = title
        self.state = state
    }

    /// What VoiceOver says after the title.
    public var stateDescription: String {
        switch state {
        case .done: "Done"
        case .active: "In progress"
        case .pending: "Not started yet"
        }
    }
}

/// The steps of a render while it's drawn: done, the one in progress, and those still to come.
public struct RenderStepList: View {
    let steps: [RenderStep]

    @ScaledMetric(relativeTo: .body) private var iconWidth: CGFloat = 24

    public init(steps: [RenderStep]) {
        self.steps = steps
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: Spacing.medium) {
            ForEach(steps) { step in
                HStack(spacing: Spacing.medium) {
                    icon(for: step.state)
                        .frame(width: iconWidth)
                    Text(step.title)
                        .fontWeight(step.state == .active ? .semibold : .regular)
                        .foregroundStyle(step.state == .pending ? .secondary : .primary)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(step.title)
                .accessibilityValue(step.stateDescription)
            }
        }
        .animation(.standard, value: steps)
    }

    @ViewBuilder
    private func icon(for state: RenderStep.State) -> some View {
        switch state {
        case .done:
            Image(systemName: "checkmark.circle.fill").foregroundStyle(.brand)
        case .active:
            ProgressView()
        case .pending:
            Image(systemName: "circle").foregroundStyle(.tertiary)
        }
    }
}

extension RenderStep {
    /// Sample steps for previews.
    static let samples = [
        RenderStep(id: "read", title: "Reading the scene", state: .done),
        RenderStep(id: "draw", title: "Drawing Elena", state: .active),
        RenderStep(id: "finish", title: "Finishing touches", state: .pending),
    ]
}

#Preview("Steps") {
    RenderStepList(steps: RenderStep.samples).padding()
}

#Preview("Steps, dark") {
    RenderStepList(steps: RenderStep.samples).padding().preferredColorScheme(.dark)
}
