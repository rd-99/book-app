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
    func setStyle(_ id: StyleID?, in store: any LocalStore) async {
        let change = StyleChange(styleID: id)
        self.change = change
        try? await store.apply(.style(bookID, id))
        // A later pick has taken over, if there's been one.
        if self.change == change { self.change = nil }
    }

    func editProgress() {
        progress = ProgressModel(bookID: bookID)
    }
}
