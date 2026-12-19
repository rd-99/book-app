import Core
import Observation

/// Book home's state: the book, and where the reader is in it.
@Observable final class BookHomeModel {
    let bookID: BookID
    private(set) var content: Loadable<BookHomeContent> = .idle

    init(bookID: BookID) {
        self.bookID = bookID
    }

    /// Loads the book and the reader's progress. What's on screen stays there while it runs, and
    /// stays if it fails: this runs again each time the reader comes back, e.g. after a capture.
    func load(from catalog: any CatalogService, and library: any LibraryService) async {
        let hasContent = content.value != nil
        if !hasContent { content = .loading }
        do {
            // A book's details don't say where the reader is; the library does.
            async let details = catalog.details(of: bookID)
            async let books = library.books()
            let (book, mine) = try await (details.summary, books.first { $0.id == bookID })
            guard let mine else { throw ServiceError.notFound }
            content = .loaded(BookHomeContent(book: book, progress: mine.progressLabel, isStarted: mine.isStarted))
        } catch is CancellationError {
            if !hasContent { content = .idle }
        } catch {
            if !hasContent { content = .failed(error.localizedDescription) }
        }
    }
}

struct BookHomeContent: Equatable {
    let book: BookSummary
    /// Where the reader is, as the server wrote it, e.g. "12. The Masquerade · p. 214".
    let progress: String
    let isStarted: Bool
}
