import Core
import DesignSystem
import MockBackend
import Store
import SwiftUI

/// A book's own screen: what it is, where the reader is in it, and the Capture button.
public struct BookHomeView: View {
    @Environment(\.catalogService) private var catalogService
    @Environment(\.libraryService) private var libraryService
    @Environment(\.momentService) private var momentService
    @Environment(\.localStore) private var store
    @Environment(\.isOnline) private var isOnline
    @State private var model: BookHomeModel
    private let capture: () -> Void

    /// - Parameter capture: Opens the scanner for this book.
    public init(bookID: BookID, capture: @escaping () -> Void) {
        _model = State(initialValue: BookHomeModel(bookID: bookID))
        self.capture = capture
    }

    public var body: some View {
        content
            // The title is in the page itself, so the bar only uses it for the back button's menu.
            .navigationTitle(model.content.value?.book.title ?? "Book")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar(removing: .title)
            .toolbar {
                ToolbarItem(placement: .primaryAction) {
                    NavigationLink(value: Route.bookSettings(model.bookID)) {
                        Label("Book Settings", systemImage: "slider.horizontal.3")
                    }
                    .accessibilityIdentifier("book-settings")
                }
            }
            .task { await model.load(from: catalogService, and: libraryService, cachedIn: store) }
            .task(id: isOnline) { if isOnline { await model.refreshMoments(from: momentService, into: store) } }
    }

    @ViewBuilder private var content: some View {
        switch model.content {
        case .idle, .loading:
            BookHomePage(content: .placeholder, capture: capture)
                .redacted(reason: .placeholder)
        case .loaded(let content):
            BookHomePage(content: content, capture: capture)
        case .failed(let message):
            LoadFailedView("Couldn't Load This Book", message: message) {
                Task { await model.load(from: catalogService, and: libraryService, cachedIn: store) }
            }
        }
    }
}

extension BookHomeContent {
    /// The shape of a book while the real one loads. Shown redacted, so it's never read.
    static let placeholder = BookHomeContent(
        book: BookSummary(id: BookID("placeholder"), title: "A Book Title", authors: ["An Author"], pageEdition: nil),
        progress: "Chapter 3 · 50% in",
        isStarted: true
    )
}
