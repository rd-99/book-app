import CoreGraphics

/// Follows images being drawn, so the reader can leave the screen, or the app, and still get them.
public protocol RenderWatching: Sendable {
    /// Follows one to its end. Watching it twice is the same as once.
    ///
    /// - Parameter place: Where in the book it is, to keep the image there and to say so. Nil if it
    ///   isn't known.
    @MainActor func watch(_ render: Render, at place: Place?)
}

/// Notifications on the phone.
public protocol PushService: Sendable {
    func permission() async -> PushPermission
    /// Shows the system's question if the reader has never seen it, and returns what's allowed now.
    /// The system only ever asks once.
    func askPermission() async -> PushPermission
    /// Tells the reader that an image is ready. Nothing happens without permission.
    func notifyReady(_ subject: RenderSubject) async
}

/// Tells the server where to send pushes. Tokens are hexadecimal, as APNs takes them.
public protocol PushTokenService: Sendable {
    /// For notifications on this phone.
    func sendPushToken(_ token: String) async throws
    /// For the Live Activity of one image.
    func sendLiveActivityToken(_ token: String, for id: RenderID) async throws
}

public enum PushPermission: Hashable, Sendable {
    case notAsked, allowed, denied
}

/// Shows images being drawn outside the app, on the Lock Screen and in the Dynamic Island.
public protocol LiveActivityService: Sendable {
    /// Only works while the app is on screen.
    func start(_ subject: RenderSubject) async
    func update(_ id: RenderID, to progress: RenderProgress) async
    /// There's nothing more to show. The last update stays on the Lock Screen for a while.
    func finish(_ id: RenderID) async
    /// Clears away every other one at once, including any from before the app was last closed.
    func keepOnly(_ ids: Set<RenderID>) async
}

/// What an image is of, in the words the reader sees outside the app. Never the book's own text.
public struct RenderSubject: Hashable, Sendable {
    public let renderID: RenderID
    /// Opens the image.
    public let link: DeepLink
    public let bookTitle: String?
    /// E.g. "12. The Masquerade · p. 214".
    public let placeLabel: String?

    public init(renderID: RenderID, link: DeepLink, bookTitle: String?, placeLabel: String?) {
        self.renderID = renderID
        self.link = link
        self.bookTitle = bookTitle
        self.placeLabel = placeLabel
    }
}

/// How an image is coming along, as shown outside the app.
public enum RenderProgress: Sendable {
    case drawing(RenderStage)
    /// Done, with a small picture of it if that could be loaded.
    case ready(CGImage?)
    case failed
    /// The connection was lost, so how it ended isn't known.
    case lostTouch
}
