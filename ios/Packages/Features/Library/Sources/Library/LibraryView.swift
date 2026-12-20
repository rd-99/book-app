import Core
import DesignSystem
import MockBackend
import Store
import SwiftUI
import UniformTypeIdentifiers

/// The reader's books and where they are in each, with a search of the shelf and an EPUB import to
/// add more. Put it in a `NavigationStack` that has a destination for `Route`.
public struct LibraryView: View {
    @Environment(\.catalogService) private var catalogService
    @Environment(\.importService) private var importService
    @Environment(\.libraryService) private var libraryService
    @Environment(\.localStore) private var store
    @State private var model: LibraryModel
    @State private var isChoosingFile = false

    private let bookAdded: () -> Void

    /// - Parameter bookAdded: Called each time the reader adds or imports a book.
    public init(bookAdded: @escaping () -> Void = {}) {
        self.init(model: LibraryModel(), bookAdded: bookAdded)
    }

    /// Starts from a model that's already doing something, for previews.
    init(model: LibraryModel, bookAdded: @escaping () -> Void = {}) {
        self.bookAdded = bookAdded
        _model = State(initialValue: model)
    }

    public var body: some View {
        content
            .navigationTitle("Library")
            .task { await model.load(from: libraryService, cachedIn: store) }
            .searchable(text: $model.searchText, prompt: "Title or author")
            .autocorrectionDisabled()  // it would change authors' names
            .task(id: model.searchRequest) { await model.search(in: catalogService) }
            .toolbar {
                ToolbarItem(placement: .primaryAction) {
                    Button("Import EPUB", systemImage: "square.and.arrow.down") { isChoosingFile = true }
                        .disabled(model.importingFile != nil)
                }
            }
            .fileImporter(isPresented: $isChoosingFile, allowedContentTypes: [.epub]) { result in
                switch result {
                case .success(let file):
                    model.startImport(of: file, with: importService, into: libraryService, cachedIn: store)
                case .failure(let error): model.couldNotOpenFile(error)
                }
            }
            .safeAreaInset(edge: .bottom) {
                if let fileName = model.importingFile {
                    ImportProgressBar(fileName: fileName, cancel: model.cancelImport)
                        .transition(.opacity)
                }
            }
            .animation(.standard, value: model.importingFile)
            .sensoryFeedback(.success, trigger: model.booksAdded)
            .onChange(of: model.booksAdded) { bookAdded() }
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
                Task { await model.add(book, to: libraryService, cachedIn: store) }
            }
        } else {
            myBooks
                .refreshable { await model.refresh(from: libraryService, cachedIn: store) }
        }
    }

    @ViewBuilder private var myBooks: some View {
        switch model.books {
        case .idle, .loading:
            BookLoadingList(label: "Loading your library")
        case .loaded(let books) where books.isEmpty:
            EmptyLibraryView { isChoosingFile = true }
                .disabled(model.importingFile != nil)
        case .loaded(let books):
            List(books) { LibraryRow(book: $0) }
                .listStyle(.plain)
                .animation(.standard, value: books)
        case .failed(let message):
            LoadFailedView("Couldn't Load Your Library", message: message) {
                Task { await model.load(from: libraryService, cachedIn: store) }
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
        .accessibilityIdentifier("book-\(book.id.rawValue)")
    }
}

/// The Library of a reader with no books yet.
struct EmptyLibraryView: View {
    let importFile: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label("No Books Yet", systemImage: "books.vertical")
        } description: {
            Text("Search for a book you're reading by its title or author, or import your own EPUB.")
        } actions: {
            Button("Import EPUB", action: importFile)
                .buttonStyle(.borderedProminent)
        }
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
