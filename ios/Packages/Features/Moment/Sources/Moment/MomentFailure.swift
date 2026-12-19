import Core

/// Why there's no image, for the reader.
struct MomentFailure: Equatable {
    let title: String
    let message: String
    let systemImage: String

    /// The artist gave up. Trying again asks for it afresh.
    static let notDrawn = MomentFailure(
        title: "Couldn't Draw This One",
        message: "Something went wrong while drawing it. Try again, or try a tweak.",
        systemImage: "paintbrush.pointed"
    )

    /// The connection dropped part way. Trying again picks up where the drawing is.
    static let connectionLost = MomentFailure(
        title: "Connection Lost",
        message: "Your image is still being drawn. Try again to catch up with it.",
        systemImage: "wifi.exclamationmark"
    )
}

extension MomentFailure {
    init(_ error: any Error) {
        if case ServiceError.offline = error {
            title = "You're Offline"
            message = "Drawing an image needs a connection. Connect to the internet and try again."
            systemImage = "wifi.slash"
        } else {
            title = "Couldn't Get Your Image"
            message = error.localizedDescription
            systemImage = "exclamationmark.triangle"
        }
    }
}
