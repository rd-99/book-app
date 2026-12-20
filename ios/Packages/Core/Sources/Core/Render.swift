import Foundation

/// An image of one moment in a book: what was asked for and how it's going.
public struct Render: Identifiable, Hashable, Sendable {
    public let id: RenderID
    public let bookID: BookID
    public let seq: Int
    public let styleID: StyleID
    /// The Tweak as the server used it: lowercased, with single spaces.
    public let tweak: String?
    /// 0 for the first image of this moment; each Regenerate adds 1.
    public let variant: Int
    public let status: RenderStatus

    public init(
        id: RenderID, bookID: BookID, seq: Int, styleID: StyleID, tweak: String?, variant: Int, status: RenderStatus
    ) {
        self.id = id
        self.bookID = bookID
        self.seq = seq
        self.styleID = styleID
        self.tweak = tweak
        self.variant = variant
        self.status = status
    }

    /// The same image, further along.
    public func with(_ status: RenderStatus) -> Render {
        Render(id: id, bookID: bookID, seq: seq, styleID: styleID, tweak: tweak, variant: variant, status: status)
    }
}

public enum RenderStatus: Hashable, Sendable {
    case queued
    case running
    case done(imageURL: URL)
    case failed

    /// Whether the status can't change any more, so there's nothing left to wait for.
    public var isFinal: Bool {
        switch self {
        case .queued, .running: false
        case .done, .failed: true
        }
    }
}

/// What to draw: a moment the reader confirmed, in a style, maybe with a Tweak.
public struct RenderRequest: Hashable, Sendable {
    public let bookID: BookID
    public let seq: Int
    public let styleID: StyleID
    public let tweak: Tweak?

    public init(bookID: BookID, seq: Int, styleID: StyleID, tweak: Tweak? = nil) {
        self.bookID = bookID
        self.seq = seq
        self.styleID = styleID
        self.tweak = tweak
    }
}
