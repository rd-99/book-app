import Core

/// How the mock behaves: how slow it is, what the reader starts with, and what goes wrong.
public struct MockConfiguration: Sendable {
    /// How long every call takes. Zero for tests and `-mockInstant`.
    public var latency: Duration
    /// The reader's books at launch. Empty for a first run.
    public var library: [LibraryBook]
    /// What every locate finds. Nil picks by the query: a chapter gives a choice of one to
    /// confirm, anything else finds one place.
    public var locateResult: LocateResult?
    /// How a new render ends.
    public var renderOutcome: RenderOutcome
    /// How many times a render is polled before it ends: queued, running, then the outcome.
    public var pollsUntilFinished: Int
    /// One operation that always fails, and how.
    public var failure: Failure?

    public init(
        latency: Duration = .milliseconds(600),
        library: [LibraryBook] = MockCatalog.library,
        locateResult: LocateResult? = nil,
        renderOutcome: RenderOutcome = .done,
        pollsUntilFinished: Int = 2,
        failure: Failure? = nil
    ) {
        self.latency = latency
        self.library = library
        self.locateResult = locateResult
        self.renderOutcome = renderOutcome
        self.pollsUntilFinished = pollsUntilFinished
        self.failure = failure
    }

    /// For tests and previews: no delay, renders finish on the first poll.
    public static var instant: MockConfiguration {
        MockConfiguration(latency: .zero, pollsUntilFinished: 0)
    }

    /// Reads the app's launch arguments: `-mockInstant` (no delays) and `-mockFirstRun` (empty
    /// library).
    public init(launchArguments: [String]) {
        self.init()
        if launchArguments.contains("-mockInstant") {
            latency = .zero
            pollsUntilFinished = 0
        }
        if launchArguments.contains("-mockFirstRun") {
            library = []
        }
    }

    public enum RenderOutcome: Sendable {
        case done, failed
    }

    public struct Failure: Sendable {
        public var operation: Operation
        public var error: ServiceError

        public init(_ operation: Operation, _ error: ServiceError) {
            self.operation = operation
            self.error = error
        }
    }

    /// Every call the mock answers, one case per service method.
    public enum Operation: CaseIterable, Sendable {
        case search, details, books, add, setProgress, locate, createRender, render, regenerate
    }
}
