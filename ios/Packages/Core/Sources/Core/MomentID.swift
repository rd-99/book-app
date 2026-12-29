/// Identifies a Moment on the phone: a place in a book the reader has images of. Made from the
/// place, so a Moment has it as soon as its first image is kept. The server's own is `ServerMomentID`.
public struct MomentID: RawRepresentable, Hashable, Sendable {
    public let bookID: BookID
    public let seq: Int

    public init(bookID: BookID, seq: Int) {
        self.bookID = bookID
        self.seq = seq
    }

    /// E.g. "bk_zb2n3t2erk/112".
    public init?(rawValue: String) {
        guard let slash = rawValue.lastIndex(of: "/"), let seq = Int(rawValue[rawValue.index(after: slash)...])
        else { return nil }
        self.init(bookID: BookID(String(rawValue[..<slash])), seq: seq)
    }

    public var rawValue: String { "\(bookID.rawValue)/\(seq)" }
}
