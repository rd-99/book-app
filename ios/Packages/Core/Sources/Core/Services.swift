import Foundation

// What the app asks of its backend. Each protocol has a live and a mock implementation.
// Every method throws a `ServiceError`, or `CancellationError` when its task is cancelled.

public protocol CatalogService: Sendable {
    /// Books whose title or author matches.
    func search(_ query: CatalogQuery) async throws -> [BookSummary]
    func details(of bookID: BookID) async throws -> BookDetails
}

public protocol LibraryService: Sendable {
    /// The reader's books, most recently changed first.
    func books() async throws -> [LibraryBook]
    /// Adds a book, not started. A book that's there already comes back unchanged.
    func add(_ bookID: BookID) async throws -> LibraryBook
    /// Sets the last paragraph read, forward or back; 0 for not started.
    func setProgress(of bookID: BookID, to seq: Int) async throws -> LibraryBook
    /// Sets the style the book's new images are drawn in, or nil for the reader's default.
    func setStyle(of bookID: BookID, to styleID: StyleID?) async throws -> LibraryBook
}

public protocol StyleService: Sendable {
    /// The reader's own styles, oldest first. The built-in ones are `ArtStyle.presets`.
    func customStyles() async throws -> [ArtStyle]
    /// Saves a style, to use in any book.
    func create(_ draft: StyleDraft) async throws -> ArtStyle
}

public protocol ImportService: Sendable {
    /// Uploads the reader's own EPUB in one request and returns once the server has read it. The
    /// book is in their library from then on. The same file again gives the same book. A file the
    /// server won't take throws `ServiceError.importRefused`.
    func importBook(from file: URL) async throws -> BookID
}

public protocol LocateService: Sendable {
    /// Finds where the reader is. Doesn't move their progress.
    func locate(_ query: LocateQuery, in bookID: BookID) async throws -> LocateResult
}

public protocol RenderService: Sendable {
    /// Asks for an image. It's done already if this exact one was drawn before; otherwise follow
    /// its `events(for:)`.
    func create(_ request: RenderRequest) async throws -> Render
    func render(_ id: RenderID) async throws -> Render
    /// The render's progress as it happens, ending after `completed` or `failed`. Connecting first
    /// replays where it is now, so it's always safe to connect again. A render that's already over
    /// sends only its last event. Cancelling the task that reads the stream closes it; the server
    /// carries on drawing.
    func events(for id: RenderID) -> AsyncThrowingStream<RenderEvent, any Error>
    /// Draws the same moment again, as its next variant.
    func regenerate(_ id: RenderID) async throws -> Render
}

public protocol MomentService: Sendable {
    /// The places in a book the reader has finished images of, in the order of the story.
    func moments(of bookID: BookID) async throws -> [ServerMoment]
    func setFavorite(_ id: ServerMomentID, to isFavorite: Bool) async throws
    /// Sets which of the Moment's images stands for it.
    func setShownImage(of id: ServerMomentID, to renderID: RenderID) async throws
}

public protocol ReportService: Sendable {
    /// Says an image looks wrong. Nobody reviews it; it's counted to see what to improve.
    func report(_ id: RenderID, because reason: ReportReason) async throws
}

public protocol EventService: Sendable {
    /// Sends something only the app can see. Sending it again is fine: it counts once.
    func send(_ event: AppEvent) async throws
}
