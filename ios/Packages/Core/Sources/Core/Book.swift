/// A book as it appears in search results and on the library's rows.
public struct BookSummary: Identifiable, Hashable, Sendable {
    public let id: BookID
    public let title: String
    public let authors: [String]
    /// Which print edition the page numbers match, e.g. "Pages match the 2023 Hardcover".
    /// Nil when the book has no page numbers.
    public let pageEdition: String?

    public init(id: BookID, title: String, authors: [String], pageEdition: String?) {
        self.id = id
        self.title = title
        self.authors = authors
        self.pageEdition = pageEdition
    }

    /// Whether the reader can say where they are with a page number. Hide page entry when false.
    public var hasPageNumbers: Bool { pageEdition != nil }
}

/// A book with its chapters, for the chapter picker.
public struct BookDetails: Identifiable, Hashable, Sendable {
    public let summary: BookSummary
    public let wordCount: Int
    /// In reading order.
    public let chapters: [Chapter]

    public init(summary: BookSummary, wordCount: Int, chapters: [Chapter]) {
        self.summary = summary
        self.wordCount = wordCount
        self.chapters = chapters
    }

    public var id: BookID { summary.id }
}

public struct Chapter: Identifiable, Hashable, Sendable {
    public let id: ChapterID
    /// 1 for the book's first chapter, prologues included, so it can differ from a printed number.
    public let order: Int
    /// The table of contents' title, as written.
    public let title: String?

    public init(id: ChapterID, order: Int, title: String?) {
        self.id = id
        self.order = order
        self.title = title
    }

    /// The title, or "Chapter 12" for a chapter without one (the same rule the server's labels use).
    public var displayTitle: String { title ?? "Chapter \(order)" }
}
