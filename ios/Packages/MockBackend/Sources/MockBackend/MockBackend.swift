import Core
import Fixtures
import Foundation
import os

/// Every service in one, kept in memory for the session:
/// an added book shows up in the library, progress moves, and a render goes from queued to its
/// outcome as it's polled or followed.
///
/// It keeps nothing itself between launches, so the app can hand it what it had last time: `recall`.
///
/// A cancelled call throws `CancellationError`, never a `ServiceError`.
public actor MockBackend: CatalogService, LibraryService, ImportService, LocateService, RenderService,
    ReportService, StyleService, MomentService, EventService, PushTokenService
{
    /// The one the app and previews share when nothing else is injected.
    public static let shared = MockBackend()

    /// Whether it can be reached.
    public nonisolated let connection: MockConnection

    private let configuration: MockConfiguration
    private let now: @Sendable () -> Date
    private let recall: (@Sendable () async -> MockMemory)?
    private var recalling: Task<MockMemory, Never>?
    private var hasRecalled = false
    private var library: [BookID: LibraryBook]
    private var styles: [ArtStyle] = []
    /// The places found by chapter, so progress set to one gets its label.
    private var chapterPlaces: [MomentID: Place] = [:]
    /// The reader's imported books, by file name.
    private var imports: [String: BookSummary] = [:]
    private var renders: [RenderID: Render] = [:]
    private var polls: [RenderID: Int] = [:]
    private var startTimes: [RenderID: ContinuousClock.Instant] = [:]
    /// Images drawn in earlier launches.
    private var earlierImages = 0
    /// Which scene each render shows: the next one each time, so that regenerating, another style
    /// and a Tweak all visibly change the image.
    private var pictures: [RenderID: Int] = [:]

    /// - Parameter recall: What it had when the app last ran. Asked for once, before the first answer, and again for
    ///   the Moments each time.
    public init(
        configuration: MockConfiguration = MockConfiguration(),
        now: @escaping @Sendable () -> Date = Date.init,
        recall: (@Sendable () async -> MockMemory)? = nil
    ) {
        self.configuration = configuration
        connection = configuration.connection ?? .online
        self.now = now
        self.recall = recall
        library = Dictionary(configuration.library.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
    }

    // MARK: CatalogService

    public func search(_ query: CatalogQuery) async throws -> [BookSummary] {
        try await answer(.search)
        let words = query.text.lowercased()
        return (MockCatalog.books + imports.values).filter { book in
            ([book.title] + book.authors).contains { $0.lowercased().contains(words) }
        }
    }

    public func details(of bookID: BookID) async throws -> BookDetails {
        try await answer(.details)
        return MockCatalog.details(of: try book(bookID))
    }

    // MARK: LibraryService

    public func books() async throws -> [LibraryBook] {
        try await answer(.books)
        return library.values.sorted { ($0.updatedAt, $0.book.title) > ($1.updatedAt, $1.book.title) }
    }

    public func add(_ bookID: BookID) async throws -> LibraryBook {
        try await answer(.add)
        return try addToLibrary(bookID)
    }

    private func addToLibrary(_ bookID: BookID) throws -> LibraryBook {
        if let existing = library[bookID] { return existing }
        let date = now()
        let added = LibraryBook(
            book: try book(bookID), furthestSeq: 0, progressLabel: "Not started", addedAt: date, updatedAt: date
        )
        library[bookID] = added
        return added
    }

    public func setProgress(of bookID: BookID, to seq: Int) async throws -> LibraryBook {
        try await answer(.setProgress)
        guard let current = library[bookID] else { throw ServiceError.notFound }
        guard seq >= 0 else {
            throw ServiceError.invalidInput(field: .position, message: "That isn't a place in this book.")
        }
        let place = MockCatalog.places[seq] ?? chapterPlaces[MomentID(bookID: bookID, seq: seq)]
        let label = seq == 0 ? "Not started" : place?.label ?? "Paragraph \(seq)"
        let moved = LibraryBook(
            book: current.book, furthestSeq: seq, progressLabel: label, styleOverride: current.styleOverride,
            addedAt: current.addedAt, updatedAt: now()
        )
        library[bookID] = moved
        return moved
    }

    public func setStyle(of bookID: BookID, to styleID: StyleID?) async throws -> LibraryBook {
        try await answer(.setStyle)
        guard let current = library[bookID] else { throw ServiceError.notFound }
        let changed = LibraryBook(
            book: current.book, furthestSeq: current.furthestSeq, progressLabel: current.progressLabel,
            styleOverride: styleID, addedAt: current.addedAt, updatedAt: now()
        )
        library[bookID] = changed
        return changed
    }

    // MARK: StyleService

    public func customStyles() async throws -> [ArtStyle] {
        try await answer(.customStyles)
        return styles
    }

    public func create(_ draft: StyleDraft) async throws -> ArtStyle {
        try await answer(.createStyle)
        let style = ArtStyle(
            id: StyleID("st_mock_\(styles.count + 1)"), name: draft.name, description: draft.description)
        styles.append(style)
        return style
    }

    // MARK: ImportService

    /// Takes any file without reading it, and names the book after it. Slower than the other calls,
    /// as uploading and parsing a book will be.
    public func importBook(from file: URL) async throws -> BookID {
        try await answer(.importBook, after: configuration.latency * 4)
        let name = file.lastPathComponent
        let title = file.deletingPathExtension().lastPathComponent
        let book =
            imports[name]
            ?? BookSummary(id: BookID("bk_mock_import_\(name)"), title: title, authors: [], pageEdition: nil)
        imports[name] = book
        return try addToLibrary(book.id).id
    }

    // MARK: LocateService

    public func locate(_ query: LocateQuery, in bookID: BookID) async throws -> LocateResult {
        try await answer(.locate)
        let book = try book(bookID)
        if case .page(let page) = query {
            guard book.hasPageNumbers else {
                throw ServiceError.invalidInput(field: .page, message: "This book has no page numbers.")
            }
            guard MockCatalog.hasPage(page) else {
                throw ServiceError.invalidInput(field: .page, message: "That isn't a page in this book.")
            }
        }
        if let result = configuration.locateResult { return result }
        if case .chapter(let id, let point) = query {
            guard let place = MockCatalog.place(in: id, at: point, of: book) else { return Fixtures.locatedByChapter }
            chapterPlaces[MomentID(bookID: bookID, seq: place.seq)] = place
            return .choices([place])
        }
        return Fixtures.locatedExactly
    }

    // MARK: RenderService

    public func create(_ request: RenderRequest) async throws -> Render {
        try await answer(.createRender)
        _ = try book(request.bookID)
        let key = MockRenderKey(request)
        if let existing = renders[key.id], existing.status != .failed { return existing }
        return start(key)
    }

    public func render(_ id: RenderID) async throws -> Render {
        try await answer(.render)
        let render = try known(id)
        guard !render.status.isFinal else { return render }
        let count = polls[id, default: 0] + 1
        polls[id] = count
        let status: RenderStatus =
            if count > configuration.pollsUntilFinished {
                outcome(of: render)
            } else {
                count == 1 && configuration.pollsUntilFinished > 1 ? .queued : .running
            }
        let updated = render.with(status)
        renders[id] = updated
        return updated
    }

    public nonisolated func events(for id: RenderID) -> AsyncThrowingStream<RenderEvent, any Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    try await follow(id) { continuation.yield($0) }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// Sends each stage at its time since the render was asked for, whether or not anyone was
    /// connected then. So stages that are over are sent at once, as a replay.
    private func follow(_ id: RenderID, send: @Sendable (RenderEvent) -> Void) async throws {
        try await answer(.renderEvents)
        let render = try known(id)
        guard var time = startTimes[id] else { throw ServiceError.notFound }
        if let last = render.status.lastEvent { return send(last) }
        for stage in RenderStage.allCases {
            send(.stage(stage))
            time += configuration.stageTime
            try await Task.sleep(until: time)
            if case .failed(at: stage) = configuration.renderOutcome { break }
        }
        let status = outcome(of: render)
        renders[id] = render.with(status)
        if let last = status.lastEvent { send(last) }
    }

    private func outcome(of render: Render) -> RenderStatus {
        switch configuration.renderOutcome {
        case .done: .done(imageURL: Fixtures.sceneURLs[pictures[render.id, default: 0]])
        case .failed: .failed
        }
    }

    public func regenerate(_ id: RenderID) async throws -> Render {
        try await answer(.regenerate)
        var key = MockRenderKey(try known(id))
        while renders[key.id] != nil { key.variant += 1 }
        return start(key)
    }

    // MARK: ReportService

    public func report(_ id: RenderID, because reason: ReportReason) async throws {
        try await answer(.report)
        _ = try known(id)
    }

    // MARK: MomentService

    /// The mock keeps no Moments of its own: it has the ones the app has now. With nothing to recall
    /// it doesn't know the book, because an empty list would clear the ones a preview shows.
    public func moments(of bookID: BookID) async throws -> [ServerMoment] {
        try await answer(.moments)
        guard let recall else { throw ServiceError.notFound }
        return await recall().moments.filter { $0.bookID == bookID }
    }

    public func setFavorite(_ id: ServerMomentID, to isFavorite: Bool) async throws {
        try await answer(.setFavorite)
    }

    public func setShownImage(of id: ServerMomentID, to renderID: RenderID) async throws {
        try await answer(.setShownImage)
    }

    // MARK: EventService

    public func send(_ event: AppEvent) async throws {
        try await answer(.sendEvent)
        Self.log.info("Got an event: \(String(describing: event.kind), privacy: .public)")
    }

    // MARK: PushTokenService

    /// The mock sends no pushes. `xcrun simctl push` can stand in for the server.
    public func sendPushToken(_ token: String) async throws {
        try await answer(.sendPushToken)
        Self.log.info("Got the push token \(token, privacy: .public)")
    }

    public func sendLiveActivityToken(_ token: String, for id: RenderID) async throws {
        try await answer(.sendLiveActivityToken)
        Self.log.info("Got a Live Activity token for \(id.rawValue, privacy: .public)")
    }

    private static let log = Logger(subsystem: "app.bookapp", category: "MockBackend")

    // MARK: Helpers

    /// Waits the configured latency, or `delay`, then fails if this operation is set to, or if there's
    /// no connection.
    private func answer(_ operation: MockConfiguration.Operation, after delay: Duration? = nil) async throws {
        let delay = delay ?? configuration.latency
        if delay > .zero {
            try await Task.sleep(for: delay)
        }
        await recallOnce()
        try Task.checkCancellation()
        guard connection.isOnline else { throw ServiceError.offline }
        if let failure = configuration.failure, failure.operation == operation {
            throw failure.error
        }
    }

    private func book(_ id: BookID) throws -> BookSummary {
        guard let book = (MockCatalog.books + imports.values + library.values.map(\.book)).first(where: { $0.id == id })
        else { throw ServiceError.notFound }
        return book
    }

    private func recallOnce() async {
        guard let recall, !hasRecalled else { return }
        let task = recalling ?? Task { await recall() }
        recalling = task
        let memory = await task.value
        // Another call may have been waiting for it too.
        guard !hasRecalled else { return }
        hasRecalled = true
        if !memory.library.isEmpty {
            library = Dictionary(memory.library.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        }
        styles = memory.styles
        earlierImages = memory.imagesDrawn
    }

    private func start(_ key: MockRenderKey) -> Render {
        let render = key.render(.queued)
        renders[key.id] = render
        polls[key.id] = nil
        startTimes[key.id] = .now
        pictures[key.id] = (earlierImages + pictures.count) % Fixtures.sceneURLs.count
        return render
    }

    /// A render from this launch, or one from an earlier launch, which its id describes.
    private func known(_ id: RenderID) throws -> Render {
        if let render = renders[id] { return render }
        guard let key = MockRenderKey(id) else { throw ServiceError.notFound }
        return start(key)
    }
}

extension RenderStatus {
    /// The event that says the render is over, if it is.
    fileprivate var lastEvent: RenderEvent? {
        switch self {
        case .queued, .running: nil
        case .done(let imageURL): .completed(imageURL: imageURL)
        case .failed: .failed
        }
    }
}
