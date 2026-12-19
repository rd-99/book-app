import SwiftUI

/// There's no image, and why.
struct MomentFailedView: View {
    let failure: MomentFailure
    let tryAgain: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label(failure.title, systemImage: failure.systemImage)
        } description: {
            Text(failure.message)
        } actions: {
            Button("Try Again", action: tryAgain)
                .buttonStyle(.borderedProminent)
        }
    }
}
