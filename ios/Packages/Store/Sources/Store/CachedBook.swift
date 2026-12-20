import Core
import Foundation
import SwiftData

/// One of the reader's books, as the server last sent it.
@Model public final class CachedBook {
    @Attribute(.unique) public internal(set) var id: String
    public internal(set) var title: String
    public internal(set) var authors: [String]
    public internal(set) var pageEdition: String?
    public internal(set) var furthestSeq: Int
    public internal(set) var progressLabel: String
    public internal(set) var styleOverride: String?
    public internal(set) var addedAt: Date
    public internal(set) var updatedAt: Date

    init(_ book: LibraryBook) {
        id = book.id.rawValue
        title = book.book.title
        authors = book.book.authors
        pageEdition = book.book.pageEdition
        furthestSeq = book.furthestSeq
        progressLabel = book.progressLabel
        styleOverride = book.styleOverride?.rawValue
        addedAt = book.addedAt
        updatedAt = book.updatedAt
    }

    func update(from book: LibraryBook) {
        title = book.book.title
        authors = book.book.authors
        pageEdition = book.book.pageEdition
        furthestSeq = book.furthestSeq
        progressLabel = book.progressLabel
        styleOverride = book.styleOverride?.rawValue
        addedAt = book.addedAt
        updatedAt = book.updatedAt
    }

    public var libraryBook: LibraryBook {
        LibraryBook(
            book: BookSummary(id: BookID(id), title: title, authors: authors, pageEdition: pageEdition),
            furthestSeq: furthestSeq,
            progressLabel: progressLabel,
            styleOverride: styleOverride.map { StyleID($0) },
            addedAt: addedAt,
            updatedAt: updatedAt
        )
    }
}
