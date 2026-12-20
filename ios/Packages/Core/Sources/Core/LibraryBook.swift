import Foundation

/// One of the reader's books and how far they've got in it.
public struct LibraryBook: Identifiable, Hashable, Sendable {
    public let book: BookSummary
    /// The last paragraph read; 0 when not started.
    public let furthestSeq: Int
    /// Where that is, e.g. "12. The Masquerade · p. 214" or "Not started". Written by the server.
    public let progressLabel: String
    /// The style its new images are drawn in. Nil for the reader's default.
    public let styleOverride: StyleID?
    public let addedAt: Date
    public let updatedAt: Date

    public init(
        book: BookSummary, furthestSeq: Int, progressLabel: String, styleOverride: StyleID? = nil, addedAt: Date,
        updatedAt: Date
    ) {
        self.book = book
        self.furthestSeq = furthestSeq
        self.progressLabel = progressLabel
        self.styleOverride = styleOverride
        self.addedAt = addedAt
        self.updatedAt = updatedAt
    }

    public var id: BookID { book.id }
    public var isStarted: Bool { furthestSeq > 0 }
}
