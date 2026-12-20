import Core
import Foundation
import Observation
import Store

/// The Confirm sheet: the place a lookup found, and moving the reader's progress there.
@Observable final class ConfirmModel: Identifiable {
    let id = UUID()
    let bookID: BookID
    /// For "That doesn't look like Dracula". Nil if the book couldn't be loaded.
    let bookTitle: String?
    /// Where the reader might be, best first. Empty when the book has nothing like the page.
    let places: [Place]

    /// The place being saved now. The view runs `save` in a task with its id.
    private(set) var confirmation: Confirmation?
    /// Why the last place couldn't be saved.
    private(set) var problem: String?

    struct Confirmation: Identifiable {
        let id = UUID()
        let place: Place
    }

    init(_ result: LocateResult, in bookID: BookID, titled bookTitle: String?) {
        self.bookID = bookID
        self.bookTitle = bookTitle
        places =
            switch result {
            case .exact(let place): [place]
            case .choices(let places): places
            case .notFound: []
            }
    }

    func confirm(_ place: Place) {
        guard confirmation == nil else { return }
        problem = nil
        confirmation = Confirmation(place: place)
    }

    /// Saves the confirmed place, if there is one, as the reader's progress. Returns it once saved.
    ///
    /// Progress is the furthest place confirmed, so it only moves forward here: going back to look
    /// at an earlier page mustn't lose the reader's place. They move it back in the book's settings.
    func save(to library: any LibraryService, cachedIn store: any LocalStore) async -> Place? {
        guard let confirmation else { return nil }
        defer { if self.confirmation?.id == confirmation.id { self.confirmation = nil } }
        let place = confirmation.place
        do {
            guard var mine = try await library.books().first(where: { $0.id == bookID }) else {
                throw ServiceError.notFound
            }
            // They may have moved back without the server knowing yet.
            if let kept = try? await store.save(mine) { mine = kept }
            if place.seq > mine.furthestSeq {
                let moved = try await library.setProgress(of: bookID, to: place.seq)
                try? await store.saveProgress(of: moved)
            }
            return Task.isCancelled ? nil : place
        } catch is CancellationError {
            return nil
        } catch {
            problem = error.localizedDescription
            return nil
        }
    }
}
