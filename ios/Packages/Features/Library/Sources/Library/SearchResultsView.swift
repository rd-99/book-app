import Core
import DesignSystem
import SwiftUI

/// What a search of the shelf found.
struct SearchResultsView: View {
    let model: LibraryModel
    let add: (BookSummary) -> Void

    var body: some View {
        switch model.results {
        case .idle, .loading:
            BookLoadingList(label: "Searching")
        case .loaded(let found) where found.isEmpty:
            ContentUnavailableView.search(text: model.searchText)
        case .loaded(let found):
            List(found) { book in
                if let mine = model.libraryBook(book.id) {
                    LibraryRow(book: mine)
                } else {
                    SearchResultRow(book: book, isAdding: model.adding.contains(book.id)) { add(book) }
                }
            }
            .listStyle(.plain)
        case .failed(let message):
            LoadFailedView("Couldn't Search", message: message, retry: model.retrySearch)
        }
    }
}

/// A book that isn't in the library yet, with a button that adds it.
struct SearchResultRow: View {
    let book: BookSummary
    let isAdding: Bool
    let add: () -> Void

    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    var body: some View {
        // At accessibility sizes the button goes under the book, or it would squeeze the title.
        let layout =
            dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading)) : AnyLayout(HStackLayout(spacing: Spacing.medium))
        layout {
            BookRow(title: book.title, authors: book.authors, progress: nil)
            Button(action: add) {
                // The label keeps its size while the spinner shows, so the row doesn't jump.
                Text("Add")
                    .opacity(isAdding ? 0 : 1)
                    .overlay { if isAdding { ProgressView() } }
            }
            .buttonStyle(.bordered)
            .buttonBorderShape(.capsule)
            .disabled(isAdding)
            .accessibilityLabel(isAdding ? "Adding \(book.title)" : "Add \(book.title) to your library")
        }
    }
}
