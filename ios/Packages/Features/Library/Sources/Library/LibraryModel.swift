import Core
import Foundation
import Observation
import Store

/// The Library screen's state: the reader's books, the shelf search, and a file being imported.
@Observable final class LibraryModel {
    /// Most recently changed first, as the server sends them.
    private(set) var books: Loadable<[LibraryBook]> = .idle
    /// What the reader has typed in the search field.
    var searchText = ""
    /// What the search found; empty when nothing matched. Idle while the text is too short to search.
    private(set) var results: Loadable<[BookSummary]> = .idle
    /// The results being added to the library right now.
    private(set) var adding: Set<BookID> = []
    /// The name of the file being imported, if one is.
    private(set) var importingFile: String?
    /// Goes up with each book added or imported, for the haptic.
    private(set) var booksAdded = 0
    /// What went wrong with something the reader did while the books stayed on screen.
    var alert: LibraryAlert?

    private var searchAttempt = 0
    @ObservationIgnored private var importTask: Task<Void, Never>?

    // MARK: My books

    /// Shows the books kept on the phone, then the server's. They stay on screen if it fails: this
    /// runs again each time the reader comes back to the Library, when old books are better than an
    /// error.
    func load(from service: any LibraryService, cachedIn store: (any LocalStore)? = nil) async {
        if let kept = try? await store?.books(), !kept.isEmpty { books = .loaded(kept) }
        _ = await reload(from: service, cachedIn: store)
    }

    /// The reader pulled to refresh, so they're told when it fails.
    func refresh(from service: any LibraryService, cachedIn store: (any LocalStore)? = nil) async {
        if let error = await reload(from: service, cachedIn: store), books.value != nil {
            alert = LibraryAlert(title: "Couldn't Refresh", message: error.localizedDescription)
        }
    }

    /// Returns why it failed, or nil when it worked or was cancelled.
    private func reload(
        from service: any LibraryService, cachedIn store: (any LocalStore)?
    ) async -> (any Error)? {
        let hasBooks = books.value != nil
        if !hasBooks { books = .loading }
        do {
            let latest = try await service.books()
            // With the changes the server hasn't been sent yet.
            books = .loaded((try? await store?.replaceBooks(with: latest)) ?? latest)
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
    func add(_ book: BookSummary, to service: any LibraryService, cachedIn store: any LocalStore) async {
        guard adding.insert(book.id).inserted else { return }
        defer { adding.remove(book.id) }
        do {
            let added = try await service.add(book.id)
            _ = try? await store.save(added)
            if let current = books.value {
                let others = current.filter { $0.id != added.id }
                books = .loaded((others + [added]).sorted { $0.updatedAt > $1.updatedAt })
            } else {
                await load(from: service, cachedIn: store)
            }
            booksAdded += 1
        } catch is CancellationError {
            // Nothing to tell the reader.
        } catch {
            alert = LibraryAlert(title: "Couldn't Add “\(book.title)”", message: error.localizedDescription)
        }
    }

    // MARK: Import

    /// Imports a file the reader picked. The model owns the task, not the screen, so opening a book
    /// meanwhile doesn't stop the import.
    func startImport(
        of file: URL, with importer: any ImportService, into library: any LibraryService,
        cachedIn store: any LocalStore
    ) {
        guard importTask == nil else { return }
        importingFile = file.lastPathComponent
        importTask = Task {
            await importBook(from: file, with: importer, into: library, cachedIn: store)
            importingFile = nil
            importTask = nil
        }
    }

    func cancelImport() {
        importTask?.cancel()
    }

    func couldNotOpenFile(_ error: any Error) {
        alert = LibraryAlert(title: "Couldn't Open the File", message: error.localizedDescription)
    }

    private func importBook(
        from file: URL, with importer: any ImportService, into library: any LibraryService,
        cachedIn store: any LocalStore
    ) async {
        // A file from the Files app can only be read between these two calls.
        let isScoped = file.startAccessingSecurityScopedResource()
        defer { if isScoped { file.stopAccessingSecurityScopedResource() } }
        do {
            _ = try await importer.importBook(from: file)
            booksAdded += 1
            await refresh(from: library, cachedIn: store)
        } catch is CancellationError {
            // The reader cancelled it.
        } catch {
            alert = LibraryAlert(title: "Couldn't Import This File", message: error.localizedDescription)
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
