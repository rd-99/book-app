import Core
import Fixtures
import Foundation

/// The catalog, library, import, locate, render and report services in one, kept in memory for the session:
/// an added book shows up in the library, progress moves, and a render goes from queued to its
/// outcome as it's polled or followed.
///
/// A cancelled call throws `CancellationError`, never a `ServiceError`.
public actor MockBackend: CatalogService, LibraryService, ImportService, LocateService, RenderService,
    ReportService
{
    /// The one the app and previews share when nothing else is injected.
    public static let shared = MockBackend()

    private let configuration: MockConfiguration
    private let now: @Sendable () -> Date
    private var library: [BookID: LibraryBook]
    /// The reader's imported books, by file name.
    private var imports: [String: BookSummary] = [:]
    private var renders: [RenderID: Render] = [:]
    private var polls: [RenderID: Int] = [:]
    private var startTimes: [RenderID: ContinuousClock.Instant] = [:]
    private var nextRenderNumber = 1
    /// In the order they were first asked for.
    private var styles: [StyleID] = []

    public init(configuration: MockConfiguration = MockConfiguration(), now: @escaping @Sendable () -> Date = Date.init)
    {
        self.configuration = configuration
        self.now = now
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
        let label = seq == 0 ? "Not started" : MockCatalog.places[seq]?.label ?? "Paragraph \(seq)"
        let moved = LibraryBook(
            book: current.book, furthestSeq: seq, progressLabel: label, addedAt: current.addedAt, updatedAt: now()
        )
        library[bookID] = moved
        return moved
    }

    // MARK: ImportService

    /// Takes any file without reading it, and names the book after it. Slower than the other calls,
    /// as uploading and parsing a book will be.
    public func importBook(from file: URL) async throws -> BookID {
        try await answer(.importBook, after: configuration.latency * 4)
        let name = file.lastPathComponent
        let title = file.deletingPathExtension().lastPathComponent
        let id = BookID("bk_mock_import_\(imports.count + 1)")
        let book = imports[name] ?? BookSummary(id: id, title: title, authors: [], pageEdition: nil)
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
        if case .chapter = query { return Fixtures.locatedByChapter }
        return Fixtures.locatedExactly
    }

    // MARK: RenderService

    public func create(_ request: RenderRequest) async throws -> Render {
        try await answer(.createRender)
        _ = try book(request.bookID)
        let tweak = request.tweak.map(Self.asTheServerKeepsIt)
        let drawn = renders.values
            .filter { $0.bookID == request.bookID && $0.seq == request.seq && $0.styleID == request.styleID }
            .filter { $0.tweak == tweak && $0.status.isDone }
            .min { $0.variant < $1.variant }
        if let drawn { return drawn }
        return start(bookID: request.bookID, seq: request.seq, styleID: request.styleID, tweak: tweak, variant: 0)
    }

    public func render(_ id: RenderID) async throws -> Render {
        try await answer(.render)
        guard let render = renders[id] else { throw ServiceError.notFound }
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
        guard let render = renders[id], var time = startTimes[id] else { throw ServiceError.notFound }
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
        case .done: .done(imageURL: Fixtures.sceneURLs[picture(for: render) % Fixtures.sceneURLs.count])
        case .failed: .failed
        }
    }

    /// The next picture for each variant, and starting one later for each style, so that both
    /// visibly change the image.
    private func picture(for render: Render) -> Int {
        render.variant + (styles.firstIndex(of: render.styleID) ?? 0)
    }

    public func regenerate(_ id: RenderID) async throws -> Render {
        try await answer(.regenerate)
        guard let original = renders[id] else { throw ServiceError.notFound }
        let variants = renders.values.filter {
            $0.bookID == original.bookID && $0.seq == original.seq && $0.styleID == original.styleID
                && $0.tweak == original.tweak
        }
        let next = (variants.map(\.variant).max() ?? original.variant) + 1
        return start(
            bookID: original.bookID, seq: original.seq, styleID: original.styleID, tweak: original.tweak, variant: next
        )
    }

    // MARK: ReportService

    public func report(_ id: RenderID, because reason: ReportReason) async throws {
        try await answer(.report)
        guard renders[id] != nil else { throw ServiceError.notFound }
    }

    // MARK: Helpers

    /// Waits the configured latency, or `delay`, then fails if this operation is set to.
    private func answer(_ operation: MockConfiguration.Operation, after delay: Duration? = nil) async throws {
        let delay = delay ?? configuration.latency
        if delay > .zero {
            try await Task.sleep(for: delay)
        }
        try Task.checkCancellation()
        if let failure = configuration.failure, failure.operation == operation {
            throw failure.error
        }
    }

    private func book(_ id: BookID) throws -> BookSummary {
        guard let book = (MockCatalog.books + imports.values).first(where: { $0.id == id })
        else { throw ServiceError.notFound }
        return book
    }

    private func start(bookID: BookID, seq: Int, styleID: StyleID, tweak: String?, variant: Int) -> Render {
        let id = RenderID("rnd_mock_\(nextRenderNumber)")
        nextRenderNumber += 1
        let render = Render(
            id: id, bookID: bookID, seq: seq, styleID: styleID, tweak: tweak, variant: variant, status: .queued)
        renders[id] = render
        startTimes[id] = .now
        if !styles.contains(styleID) { styles.append(styleID) }
        return render
    }

    /// Lowercased, with single spaces, as the server stores a Tweak.
    private static func asTheServerKeepsIt(_ tweak: Tweak) -> String {
        tweak.text.lowercased().split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }
}

extension RenderStatus {
    fileprivate var isDone: Bool {
        if case .done = self { true } else { false }
    }

    /// The event that says the render is over, if it is.
    fileprivate var lastEvent: RenderEvent? {
        switch self {
        case .queued, .running: nil
        case .done(let imageURL): .completed(imageURL: imageURL)
        case .failed: .failed
        }
    }
}

extension Render {
    fileprivate func with(_ status: RenderStatus) -> Render {
        Render(id: id, bookID: bookID, seq: seq, styleID: styleID, tweak: tweak, variant: variant, status: status)
    }
}
