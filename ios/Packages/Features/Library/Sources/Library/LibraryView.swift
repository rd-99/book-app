import Core
import DesignSystem
import MockBackend
import SwiftUI

/// The reader's books and where they are in each, and a search of the shelf to add more. Put it in a `NavigationStack` that has a
/// destination for `Route`.
public struct LibraryView: View {
    @Environment(\.catalogService) private var catalogService
    @Environment(\.libraryService) private var libraryService
    @State private var model: LibraryModel

    public init() { self.init(model: LibraryModel()) }

    /// Starts from a model that's already doing something, for previews.
    init(model: LibraryModel) {
        _model = State(initialValue: model)
    }

    public var body: some View {
        content
            .navigationTitle("Library")
            .task { await model.load(from: libraryService) }
            .searchable(text: $model.searchText, prompt: "Title or author")
            .autocorrectionDisabled()  // it would change authors' names
            .task(id: model.searchRequest) { await model.search(in: catalogService) }
            .sensoryFeedback(.success, trigger: model.booksAdded)
            .alert(
                model.alert?.title ?? "",
                isPresented: $model.alert.isPresented,
                presenting: model.alert
            ) { _ in
            } message: { alert in
                Text(alert.message)
            }
    }

    @ViewBuilder private var content: some View {
        if model.isSearching {
            SearchResultsView(model: model) { book in
                Task { await model.add(book, to: libraryService) }
            }
        } else {
            myBooks
                .refreshable { await model.refresh(from: libraryService) }
        }
    }

    @ViewBuilder private var myBooks: some View {
        switch model.books {
        case .idle, .loading:
            BookLoadingList(label: "Loading your library")
        case .loaded(let books) where books.isEmpty:
            EmptyLibraryView()
        case .loaded(let books):
            List(books) { LibraryRow(book: $0) }
                .listStyle(.plain)
                .animation(.standard, value: books)
        case .failed(let message):
            LoadFailedView("Couldn't Load Your Library", message: message) {
                Task { await model.load(from: libraryService) }
            }
        }
    }
}

/// One of the reader's books. Opens its home.
struct LibraryRow: View {
    let book: LibraryBook

    var body: some View {
        NavigationLink(value: Route.bookHome(book.id)) {
            BookRow(title: book.book.title, authors: book.book.authors, progress: book.progressLabel)
        }
    }
}

/// The Library of a reader with no books yet.
struct EmptyLibraryView: View {
    var body: some View {
        ContentUnavailableView(
            "No Books Yet",
            systemImage: "books.vertical",
            description: Text("Search for a book you're reading by its title or author.")
        )
    }
}

/// Grey rows in the shape of books, while the real ones load.
struct BookLoadingList: View {
    /// What VoiceOver says in place of the rows.
    let label: String

    private static let titles = ["Pride and Prejudice", "Dracula", "The Time Machine", "Frankenstein"]

    var body: some View {
        List(Self.titles, id: \.self) { title in
            BookRow(title: title, authors: ["An author"], progress: "Chapter 3 · 50% in")
        }
        .listStyle(.plain)
        .redacted(reason: .placeholder)
        .scrollDisabled(true)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label)
    }
}
