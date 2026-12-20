import Core
import Foundation
import Observation
import Store

/// The sheet for changing where the reader is, forward or back. Only a chapter needs a connection, to
/// look it up.
@Observable final class ProgressModel: Identifiable {
    let id = UUID()
    let bookID: BookID
    /// The book, for its chapters.
    private(set) var book: Loadable<BookDetails> = .idle
    var chapter: ChapterID? { didSet { problem = nil } }
    var point = ChapterPoint.start { didSet { problem = nil } }

    /// Being saved now. The view runs `save` in a task with its id.
    private(set) var submission: Submission?
    /// Why the last change wasn't saved.
    private(set) var problem: String?

    enum Choice: Hashable {
        case notStarted
        case place(Place)
        /// Somewhere the server has to look up.
        case chapter(ChapterID, ChapterPoint)
    }

    struct Submission: Identifiable {
        let id = UUID()
        let choice: Choice
    }

    init(bookID: BookID) {
        self.bookID = bookID
    }

    func load(from catalog: any CatalogService) async {
        guard book.value == nil else { return }
        book = .loading
        do {
            book = .loaded(try await catalog.details(of: bookID))
        } catch is CancellationError {
            book = .idle
        } catch {
            book = .failed(error.localizedDescription)
        }
    }

    func choose(_ choice: Choice) {
        guard submission == nil else { return }
        problem = nil
        submission = Submission(choice: choice)
    }

    func chooseChapter() {
        if let chapter { choose(.chapter(chapter, point)) }
    }

    /// Saves what was chosen, if anything was. Returns whether it did.
    func save(with locate: any LocateService, in store: any LocalStore) async -> Bool {
        guard let submission else { return false }
        defer { if self.submission?.id == submission.id { self.submission = nil } }
        do {
            let place = try await place(for: submission.choice, from: locate)
            try Task.checkCancellation()
            try await store.apply(
                .progress(bookID, seq: place?.seq ?? 0, label: place?.label ?? "Not started"))
            return true
        } catch is CancellationError {
            return false
        } catch {
            problem = error.localizedDescription
            return false
        }
    }

    /// Nil for not started.
    private func place(for choice: Choice, from locate: any LocateService) async throws -> Place? {
        switch choice {
        case .notStarted: return nil
        case .place(let place): return place
        case .chapter(let id, let point):
            switch try await locate.locate(.chapter(id, point), in: bookID) {
            case .exact(let place): return place
            case .choices(let places):
                guard let first = places.first else { throw ServiceError.notFound }
                return first
            case .notFound: throw ServiceError.notFound
            }
        }
    }
}
