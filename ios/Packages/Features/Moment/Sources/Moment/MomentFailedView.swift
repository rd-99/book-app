import SwiftUI

/// There's no image, and why.
struct MomentFailedView: View {
    let failure: MomentFailure
    let tryAgain: () -> Void
    /// Goes to the field for changing the image.
    let tryTweak: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label(failure.title, systemImage: failure.systemImage)
        } description: {
            Text(failure.message)
        } actions: {
            Button("Try Again", action: tryAgain)
                .buttonStyle(.borderedProminent)
            // A change only helps when the artist couldn't draw it.
            if failure == .notDrawn {
                Button("Try a Tweak", action: tryTweak)
            }
        }
    }
}
