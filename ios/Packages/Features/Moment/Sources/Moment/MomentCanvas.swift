import Core
import DesignSystem
import ImageLoading
import SwiftUI

/// The frame an image is drawn in: the steps first, then the image in the same place. It has an
/// image's shape, and grows taller when large text needs the room.
struct MomentCanvas: View {
    let phase: MomentModel.Phase
    let place: Place?
    let tryAgain: () -> Void
    /// Called when the image appears.
    let imageShown: () -> Void

    var body: some View {
        ZStack {
            Color.clear.aspectRatio(Self.shape, contentMode: .fit)
            switch phase {
            case .drawing(let stage):
                DrawingSteps(stage: stage).transition(.opacity)
            case .done(let imageURL):
                LoadedImage(url: imageURL, description: description, loaded: imageShown)
                    .aspectRatio(Self.shape, contentMode: .fit)
                    .transition(.opacity)
            case .failed(let failure):
                MomentFailedView(failure: failure, tryAgain: tryAgain).transition(.opacity)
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

    /// The server doesn't describe its images yet, so this says which moment it is.
    private var description: String {
        if let place { "Illustration of \(place.label)" } else { "Illustration of this moment" }
    }

    /// Renders are portrait, 3:4 (PRODUCT.md §10).
    private static let shape: CGFloat = 3 / 4
}
