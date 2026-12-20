import Core
import Observation
import Store

/// The Book settings screen's state: the book's own style and where the reader is. The book itself
/// comes from the store.
@Observable final class BookSettingsModel {
    let bookID: BookID
    /// Whether the sheet for the book's style is up.
    var isPickingStyle = false
    /// The sheet for changing where the reader is, when it's up.
    var progress: ProgressModel?
    /// Why the last change of style wasn't saved.
    private(set) var problem: String?
    /// The style being saved, shown as picked meanwhile.
    private(set) var change: StyleChange?

    struct StyleChange: Equatable {
        /// Nil for the reader's default.
        let styleID: StyleID?
    }

    init(bookID: BookID) {
        self.bookID = bookID
    }

    func styleOverride(of book: LibraryBook) -> StyleID? {
        change.map(\.styleID) ?? book.styleOverride
    }

    /// Sets the book's own style, or nil for the reader's default.
    func setStyle(_ id: StyleID?, in library: any LibraryService, cachedIn store: any LocalStore) async {
        let change = StyleChange(styleID: id)
        self.change = change
        problem = nil
        do {
            try await store.save(try await library.setStyle(of: bookID, to: id))
        } catch {
            problem = error.localizedDescription
        }
        // A later pick has taken over, if there's been one.
        if self.change == change { self.change = nil }
    }

    func editProgress() {
        progress = ProgressModel(bookID: bookID)
    }
}
