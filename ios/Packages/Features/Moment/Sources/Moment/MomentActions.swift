import DesignSystem
import SwiftUI

/// What the reader can do about the image on screen: draw it again, or say it looks wrong.
struct MomentActions: View {
    let model: MomentModel

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: Spacing.medium) { actions }
            VStack(spacing: Spacing.small) { actions }
        }
        .controlSize(.large)
    }

    @ViewBuilder private var actions: some View {
        Button("Regenerate", systemImage: "arrow.clockwise", action: model.regenerate)
            .buttonStyle(.bordered)
            .disabled(!model.canRegenerate)
            .accessibilityHint("Draws this moment again")
        if model.selectedTake?.isReported == true {
            Label("Thanks for telling us", systemImage: "checkmark")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .frame(minHeight: Spacing.minimumTapTarget)
        } else {
            Button("This looks wrong", systemImage: "flag", action: model.startReport)
                .buttonStyle(.borderless)
                .frame(minHeight: Spacing.minimumTapTarget)
                .disabled(!model.canReport)
        }
    }
}
