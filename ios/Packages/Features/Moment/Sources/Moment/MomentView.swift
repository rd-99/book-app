import Core
import MockBackend
import Store
import SwiftData
import SwiftUI

/// The Moment screen. A new image is drawn in the book's style, or the reader's default. One that's kept on the
/// phone opens with the rest of its Moment, without asking the server.
public struct MomentView: View {
    private let subject: MomentSubject

    @Query private var saved: [SavedImage]
    @Query private var books: [CachedBook]
    @Environment(\.settingsStore) private var settings

    public init(_ subject: MomentSubject) {
        self.subject = subject
        let (renderID, bookID) =
            switch subject {
            case .existing(let id): (id.rawValue, "")
            case .new(let bookID, _): ("", bookID.rawValue)
            }
        _saved = Query(filter: #Predicate { $0.id == renderID })
        _books = Query(filter: #Predicate { $0.id == bookID })
    }

    public var body: some View {
        MomentScreen(model: model)
    }

    /// Only the first one is used: the screen keeps it.
    private var model: MomentModel {
        if case .existing(let id) = subject, let moment = saved.first?.moment {
            MomentModel(moment.renders, at: moment.place, showing: id)
        } else {
            MomentModel(subject, defaultStyle: settings.styleID(for: books.first?.libraryBook.styleOverride))
        }
    }
}
