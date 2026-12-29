import Core
import Observation
import Store

/// Book home's state: the book, and where the reader is in it.
@Observable final class BookHomeModel {
    let bookID: BookID
    private(set) var content: Loadable<BookHomeContent> = .idle

    init(bookID: BookID) {
        self.bookID = bookID
    }

    /// Shows the book and the reader's progress as kept on the phone, then as the server has them.
    /// They stay on screen if it fails: this runs again each time the reader comes back, e.g. after
    /// a capture.
    func load(from catalog: any CatalogService, and library: any LibraryService, cachedIn store: any LocalStore) async {
        if let kept = try? await store.books().first(where: { $0.id == bookID }) {
            content = .loaded(BookHomeContent(kept))
        }
        let hasContent = content.value != nil
        if !hasContent { content = .loading }
        do {
            // A book's details don't say where the reader is; the library does.
            async let details = catalog.details(of: bookID)
            async let books = library.books()
            let (book, mine) = try await (details.summary, books.first { $0.id == bookID })
            guard var mine else { throw ServiceError.notFound }
            // With the changes the server hasn't been sent yet.
            if let kept = try? await store.save(mine) { mine = kept }
            content = .loaded(BookHomeContent(book: book, progress: mine.progressLabel, isStarted: mine.isStarted))
        } catch is CancellationError {
            if !hasContent { content = .idle }
        } catch {
            if !hasContent { content = .failed(error.localizedDescription) }
        }
    }

    /// Takes the server's Moments into the store, which the screen shows. If that fails, what the
    /// phone has stays.
    func refreshMoments(from service: any MomentService, into store: any LocalStore) async {
        try? await store.refreshMoments(of: bookID, from: service)
    }
}

struct BookHomeContent: Equatable {
    let book: BookSummary
    /// Where the reader is, as the server wrote it, e.g. "12. The Masquerade · p. 214".
    let progress: String
    let isStarted: Bool
}

extension BookHomeContent {
    init(_ mine: LibraryBook) {
        self.init(book: mine.book, progress: mine.progressLabel, isStarted: mine.isStarted)
    }
}
