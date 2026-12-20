/// Identifies a Moment: a place in a book the reader has images of. Made from the place until the
/// server keeps Moments and gives them ids.
public struct MomentID: RawRepresentable, Hashable, Sendable {
    public let rawValue: String

    public init(rawValue: String) {
        self.rawValue = rawValue
    }

    public init(bookID: BookID, seq: Int) {
        rawValue = "\(bookID.rawValue)/\(seq)"
    }
}
