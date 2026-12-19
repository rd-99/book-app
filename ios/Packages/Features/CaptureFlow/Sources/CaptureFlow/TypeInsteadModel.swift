import Core
import Foundation
import Observation

/// The Type instead form: a page number, a chapter and how far into it, or a phrase off the page.
@Observable final class TypeInsteadModel: Identifiable {
    enum Method: CaseIterable {
        case page, chapter, phrase
    }

    let id = UUID()
    let bookID: BookID
    /// The book, for its chapters and whether it has page numbers.
    private(set) var book: Loadable<BookDetails> = .idle

    var method = Method.phrase { didSet { problem = nil } }
    var page = "" { didSet { if page != oldValue { problem = nil } } }
    var chapter: ChapterID? { didSet { problem = nil } }
    var point = ChapterPoint.start { didSet { problem = nil } }
    var phrase = "" { didSet { if phrase != oldValue { problem = nil } } }

    /// What was wrong with the last attempt, shown next to what was typed until it changes.
    private(set) var problem: String?
    /// Being looked up now. The view runs `find` in a task with its id, so closing the form stops it.
    private(set) var search: Search?

    struct Search: Identifiable {
        let id = UUID()
        let query: LocateQuery
    }

    init(bookID: BookID) {
        self.bookID = bookID
    }

    func load(from catalog: any CatalogService) async {
        guard book.value == nil else { return }
        book = .loading
        do {
            let details = try await catalog.details(of: bookID)
            method = Self.methods(for: details)[0]
            book = .loaded(details)
        } catch is CancellationError {
            book = .idle
        } catch {
            book = .failed(error.localizedDescription)
        }
    }

    /// The easiest first. A page number only for a book that has them.
    static func methods(for book: BookDetails) -> [Method] {
        book.summary.hasPageNumbers ? Method.allCases : [.chapter, .phrase]
    }

    /// What to look up, once there's enough to go on.
    var query: LocateQuery? {
        switch method {
        case .page:
            let page = page.trimmingCharacters(in: .whitespacesAndNewlines)
            return page.isEmpty ? nil : .page(page)
        case .chapter:
            return chapter.map { .chapter($0, point) }
        case .phrase:
            return Phrase(phrase).map { .phrase($0) }
        }
    }

    /// How many more words a phrase needs, or nil when it has enough.
    var missingWords: Int? {
        let missing = Phrase.minimumWords - Phrase.wordCount(of: phrase)
        return missing > 0 ? missing : nil
    }

    func find() {
        guard search == nil, book.value != nil, let query else { return }
        problem = nil
        search = Search(query: query)
    }

    /// Looks up what was typed, if it was sent. Returns nil when there's nothing to show for it.
    func runSearch(with locate: any LocateService) async -> LocateResult? {
        guard let search else { return nil }
        defer { if self.search?.id == search.id { self.search = nil } }
        do {
            let result = try await locate.locate(search.query, in: bookID)
            return Task.isCancelled ? nil : result
        } catch is CancellationError {
            return nil
        } catch {
            problem = error.localizedDescription
            return nil
        }
    }
}
