import DesignSystem
import SwiftUI

/// Says the image on screen looks wrong, then thanks the reader quietly.
struct ReportButton: View {
    let model: MomentModel

    var body: some View {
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
