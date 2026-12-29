import Core

/// Sends the reader's changes to the server, oldest first, then what only the app saw. One that can't
/// be sent stays in the store for the next time; one the server will never take is dropped.
public actor EditSender {
    private let store: any LocalStore
    private let library: any LibraryService
    private let moments: any MomentService
    private let events: any EventService
    private var isSending = false
    /// Whether something changed while sending, so there may be more.
    private var hasMore = false

    public init(
        store: any LocalStore, library: any LibraryService, moments: any MomentService, events: any EventService
    ) {
        self.store = store
        self.library = library
        self.moments = moments
        self.events = events
    }

    /// Sends what there is in a task of its own, so whoever asks can go away meanwhile. Asking while
    /// it's sending makes it look again after, rather than send anything twice.
    public func start() {
        hasMore = true
        guard !isSending else { return }
        isSending = true
        Task { await sendAll() }
    }

    private func sendAll() async {
        while hasMore {
            hasMore = false
            await sendEdits()
            await sendEvents()
        }
        isSending = false
    }

    private func sendEdits() async {
        for unsent in (try? await store.unsentEdits()) ?? [] {
            do {
                let book = try await send(unsent.edit)
                try? await store.settle(unsent)
                if let book { _ = try? await store.save(book) }
            } catch ServiceError.notFound, ServiceError.invalidInput {
                try? await store.settle(unsent)
            } catch ServiceError.offline {
                // The rest would fail too.
                return
            } catch {
                // It may work next time.
            }
        }
    }

    private func sendEvents() async {
        for event in (try? await store.unsentEvents()) ?? [] {
            do {
                try await events.send(event)
                try? await store.settle(event)
            } catch ServiceError.notFound, ServiceError.invalidInput, ServiceError.unexpected {
                // The book is gone, or the server refused it, and will again. The reader typed none of
                // it, so a refusal mostly comes as `unexpected`.
                try? await store.settle(event)
            } catch {
                // It may work next time. The rest would most likely fail too.
                return
            }
        }
    }

    /// Returns the book as the server now has it, if it was one that changed.
    private func send(_ edit: ReaderEdit) async throws -> LibraryBook? {
        switch edit {
        case .progress(let bookID, let seq, _): return try await library.setProgress(of: bookID, to: seq)
        case .style(let bookID, let styleID): return try await library.setStyle(of: bookID, to: styleID)
        case .favorite(let momentID, let isFavorite):
            try await moments.setFavorite(serverID(of: momentID), to: isFavorite)
        case .shownImage(let momentID, let renderID):
            try await moments.setShownImage(of: serverID(of: momentID), to: renderID)
        }
        return nil
    }

    /// Asks the server for the book's Moments if the phone hasn't seen this one's id yet, as when its
    /// first image was only just drawn.
    private func serverID(of id: MomentID) async throws -> ServerMomentID {
        if let known = try await store.serverID(of: id) { return known }
        try await store.refreshMoments(of: id.bookID, from: moments)
        guard let found = try await store.serverID(of: id) else { throw ServiceError.notFound }
        return found
    }
}
