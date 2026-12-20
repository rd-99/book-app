/// How the reader says where they are in a book.
public enum LocateQuery: Hashable, Sendable {
    /// Text read off a photo or screenshot of the page. Keep its line breaks: the server needs
    /// them to rejoin words hyphenated at a line end. `footer` is a Kindle screenshot's footer,
    /// e.g. "Location 2345" or "42%".
    case photo(text: String, footer: String?)
    case phrase(Phrase)
    /// A printed page number, e.g. "214" or "xii". Only for a book with page numbers.
    case page(String)
    case chapter(ChapterID, ChapterPoint)
}

/// How far into a chapter.
public enum ChapterPoint: CaseIterable, Hashable, Sendable {
    case start, middle, end

    public var title: String {
        switch self {
        case .start: "Start"
        case .middle: "Middle"
        case .end: "End"
        }
    }
}

/// A place in a book, for the reader to confirm.
public struct Place: Identifiable, Hashable, Sendable {
    /// The last paragraph read at this place. An image made here uses nothing after it.
    public let seq: Int
    /// E.g. "12. The Masquerade · p. 214". Written by the server.
    public let label: String
    public let chapter: Chapter
    /// The printed page, when the book has page numbers.
    public let page: String?

    public init(seq: Int, label: String, chapter: Chapter, page: String?) {
        self.seq = seq
        self.label = label
        self.chapter = chapter
        self.page = page
    }

    /// Unique among one query's places, not across books.
    public var id: Int { seq }
}

public enum LocateResult: Hashable, Sendable {
    /// One place to confirm.
    case exact(Place)
    /// A few places to choose from, best first. Can be just one, when the server isn't sure of it.
    case choices([Place])
    /// Ask for a retake or another way in.
    case notFound
}
