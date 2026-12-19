import Core
import Foundation
import Observation

/// The Library screen's state: the reader's books, and the shelf search over them.
@Observable final class LibraryModel {
    /// Most recently changed first, as the server sends them.
    private(set) var books: Loadable<[LibraryBook]> = .idle
    /// What the reader has typed in the search field.
    var searchText = ""
    /// What the search found; empty when nothing matched. Idle while the text is too short to search.
    private(set) var results: Loadable<[BookSummary]> = .idle
    /// The results being added to the library right now.
    private(set) var adding: Set<BookID> = []
    /// Goes up with each book added, for the haptic.
    private(set) var booksAdded = 0
    /// What went wrong with something the reader did while the books stayed on screen.
    var alert: LibraryAlert?

    private var searchAttempt = 0

    // MARK: My books

    /// Loads the books. Books already on screen stay there while it runs, and stay if it fails:
    /// this runs again each time the reader comes back to the Library, when old books are better
    /// than an error.
    func load(from service: any LibraryService) async {
        _ = await reload(from: service)
    }

    /// The reader pulled to refresh, so they're told when it fails.
    func refresh(from service: any LibraryService) async {
        if let error = await reload(from: service), books.value != nil {
            alert = LibraryAlert(title: "Couldn't Refresh", message: error.localizedDescription)
        }
    }

    /// Returns why it failed, or nil when it worked or was cancelled.
    private func reload(from service: any LibraryService) async -> (any Error)? {
        let hasBooks = books.value != nil
        if !hasBooks { books = .loading }
        do {
            books = .loaded(try await service.books())
        } catch is CancellationError {
            if !hasBooks { books = .idle }
        } catch {
            if !hasBooks { books = .failed(error.localizedDescription) }
            return error
        }
        return nil
    }

    // MARK: Search

    /// How long the reader has to stop typing before a search is sent.
    static let searchDelay = Duration.milliseconds(300)

    /// One search to run. The view runs `search(in:)` in a task with this id, so a new letter, or
    /// trying again, cancels the search before it.
    var searchRequest: SearchRequest { SearchRequest(query: CatalogQuery(searchText), attempt: searchAttempt) }

    /// Whether the results show instead of the reader's books.
    var isSearching: Bool { searchRequest.query != nil }

    func search(in service: any CatalogService) async {
        guard let query = searchRequest.query else {
            results = .idle
            return
        }
        // Results already on screen stay until the new ones arrive, so the list doesn't flicker.
        if results.value?.isEmpty != false { results = .loading }
        do {
            try await Task.sleep(for: Self.searchDelay)
            let found = try await service.search(query)
            try Task.checkCancellation()
            results = .loaded(found)
        } catch is CancellationError {
            // A newer search took over.
        } catch {
            results = .failed(error.localizedDescription)
        }
    }

    func retrySearch() {
        searchAttempt += 1
    }

    /// The reader's copy of a book that a search found, if they have it.
    func libraryBook(_ id: BookID) -> LibraryBook? {
        books.value?.first { $0.id == id }
    }

    /// Adds a search result to the library. If it's there already, the server returns it unchanged.
    func add(_ book: BookSummary, to service: any LibraryService) async {
        guard adding.insert(book.id).inserted else { return }
        defer { adding.remove(book.id) }
        do {
            let added = try await service.add(book.id)
            if let current = books.value {
                let others = current.filter { $0.id != added.id }
                books = .loaded((others + [added]).sorted { $0.updatedAt > $1.updatedAt })
            } else {
                await load(from: service)
            }
            booksAdded += 1
        } catch is CancellationError {
            // Nothing to tell the reader.
        } catch {
            alert = LibraryAlert(title: "Couldn't Add “\(book.title)”", message: error.localizedDescription)
        }
    }
}

struct SearchRequest: Equatable {
    /// Nil when there's too little text to search for.
    let query: CatalogQuery?
    let attempt: Int
}

/// A message shown over the Library.
struct LibraryAlert: Equatable {
    let title: String
    let message: String
}
