import Core

/// What the Moment screen shows.
public enum MomentSubject: Hashable, Sendable {
    /// A new image of a place the reader has confirmed. The book's text after it is never used.
    case new(BookID, Place)
    /// An image that was asked for before.
    case existing(RenderID)
}
