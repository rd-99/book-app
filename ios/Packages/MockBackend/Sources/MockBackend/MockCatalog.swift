import Core
import Fixtures
import Foundation

/// The books the mock knows, from the recorded API responses.
public enum MockCatalog {
    /// Dracula and Pride and Prejudice in progress, and Frankenstein not started.
    public static let library = Fixtures.library

    /// Every book the mock can find, add or open.
    static let books: [BookSummary] = {
        var seen = Set<BookID>()
        let all =
            Fixtures.searchResults + Fixtures.library.map(\.book)
            + [Fixtures.dracula.summary, Fixtures.prideAndPrejudice.summary]
        return all.filter { seen.insert($0.id).inserted }
    }()

    /// The book's chapters: recorded for Dracula and Pride and Prejudice, ten untitled ones for
    /// any other.
    static func details(of book: BookSummary) -> BookDetails {
        let recorded = [Fixtures.dracula, Fixtures.prideAndPrejudice].first { $0.id == book.id }
        return recorded
            ?? BookDetails(
                summary: book,
                wordCount: 75_000,
                chapters: (1...10).map { Chapter(id: ChapterID("\(book.id.rawValue)_ch\($0)"), order: $0, title: nil) }
            )
    }

    /// Every book with page numbers has 400 pages, after front matter numbered i, ii, iii and so on.
    static func hasPage(_ page: String) -> Bool {
        if let number = Int(page) { return (1...400).contains(number) }
        return page.lowercased().wholeMatch(of: /x{0,3}(ix|iv|v?i{0,3})/) != nil && !page.isEmpty
    }

    /// The places the locate fixtures name, so progress set to one of them gets its label.
    static let places: [Int: Place] = {
        let results = [Fixtures.locatedExactly, Fixtures.locatedChoices, Fixtures.locatedByChapter]
        let places = results.flatMap { result -> [Place] in
            switch result {
            case .exact(let place): [place]
            case .choices(let places): places
            case .notFound: []
            }
        }
        return Dictionary(places.map { ($0.seq, $0) }, uniquingKeysWith: { first, _ in first })
    }()
}
