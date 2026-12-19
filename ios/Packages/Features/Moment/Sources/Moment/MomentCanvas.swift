import Core
import DesignSystem
import ImageLoading
import SwiftUI

/// The frame an image is drawn in: the steps first, then the image in the same place. It has an
/// image's shape, and grows taller when large text needs the room.
struct MomentCanvas: View {
    let phase: MomentTake.Phase
    /// What VoiceOver says the image is.
    let description: String
    let tryAgain: () -> Void
    let tryTweak: () -> Void
    /// Called when the image appears.
    let imageShown: () -> Void

    var body: some View {
        ZStack {
            Color.clear.aspectRatio(Self.shape, contentMode: .fit)
            switch phase {
            case .drawing(let stage):
                DrawingSteps(stage: stage)
                    .accessibilityElement(children: .contain)
                    .accessibilityIdentifier("drawing-steps")
                    .transition(.opacity)
            case .done(let imageURL):
                LoadedImage(url: imageURL, description: description, loaded: imageShown)
                    .accessibilityIdentifier("moment-image")
                    .aspectRatio(Self.shape, contentMode: .fit)
                    .transition(.opacity)
            case .failed(let failure):
                MomentFailedView(failure: failure, tryAgain: tryAgain, tryTweak: tryTweak)
                    .transition(.opacity)
            }
        }
        .frame(maxWidth: .infinity)
        .background(.fill.quaternary)
        .clipShape(.rect(cornerRadius: Radius.large))
        .pinchToZoom(isEnabled: isDone)
        .animation(.standard, value: phase)
    }

    private var isDone: Bool {
        if case .done = phase { true } else { false }
    }

    /// Renders are portrait, 3:4 (PRODUCT.md §10).
    private static let shape: CGFloat = 3 / 4
}
