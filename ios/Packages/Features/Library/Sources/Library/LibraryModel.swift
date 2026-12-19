import Core
import Observation

/// The Library screen's state: the reader's books.
@Observable final class LibraryModel {
    /// Most recently changed first, as the server sends them.
    private(set) var books: Loadable<[LibraryBook]> = .idle
    /// What went wrong with something the reader did while the books stayed on screen.
    var alert: LibraryAlert?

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
}

/// A message shown over the Library.
struct LibraryAlert: Equatable {
    let title: String
    let message: String
}
