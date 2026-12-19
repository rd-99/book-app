import DesignSystem
import SwiftUI

/// Why an image couldn't load, in the space it would fill. In a space too small for the words,
/// it's just the button.
struct ImageFailedView: View {
    let message: String
    let tryAgain: () -> Void

    var body: some View {
        ViewThatFits {
            VStack(spacing: Spacing.medium) {
                Image(systemName: "photo.badge.exclamationmark")
                    .font(.largeTitle)
                    .foregroundStyle(.secondary)
                    .accessibilityHidden(true)
                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                Button("Try Again", action: tryAgain).buttonStyle(.bordered)
            }
            .padding(Spacing.large)
            Button("Try Again", systemImage: "arrow.clockwise", action: tryAgain)
                .labelStyle(.iconOnly)
                .buttonStyle(.bordered)
                .accessibilityHint(message)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
