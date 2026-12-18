import SwiftUI

/// What a screen shows when its content couldn't load, with a way to try again.
public struct LoadFailedView: View {
    let title: String
    let message: String
    let retry: () -> Void

    /// - Parameter message: Why, written for the reader, e.g. a `ServiceError`'s description.
    public init(_ title: String = "Couldn't Load", message: String, retry: @escaping () -> Void) {
        self.title = title
        self.message = message
        self.retry = retry
    }

    public var body: some View {
        ContentUnavailableView {
            Label(title, systemImage: "exclamationmark.triangle")
        } description: {
            Text(message)
        } actions: {
            Button("Try Again", action: retry)
                .buttonStyle(.borderedProminent)
        }
    }
}

#Preview("Load failed") {
    LoadFailedView(message: "You're offline. Connect to the internet and try again.") {}
}

#Preview("Load failed, dark") {
    LoadFailedView(message: "You're offline. Connect to the internet and try again.") {}
        .preferredColorScheme(.dark)
}
