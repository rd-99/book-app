import Core
import Fixtures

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
    /// How long each `RenderStage` takes when a render is followed by its events.
    public var stageTime: Duration
    /// A pretend connection, or nil to go by the phone's own.
    public var connection: MockConnection?
    /// One operation that always fails, and how.
    public var failure: Failure?

    public init(
        latency: Duration = .milliseconds(600),
        library: [LibraryBook] = MockCatalog.library,
        locateResult: LocateResult? = nil,
        renderOutcome: RenderOutcome = .done,
        pollsUntilFinished: Int = 2,
        stageTime: Duration = .milliseconds(1500),
        connection: MockConnection? = nil,
        failure: Failure? = nil
    ) {
        self.latency = latency
        self.library = library
        self.locateResult = locateResult
        self.renderOutcome = renderOutcome
        self.pollsUntilFinished = pollsUntilFinished
        self.stageTime = stageTime
        self.connection = connection
        self.failure = failure
    }

    /// For tests and previews: no delay, renders finish at once.
    public static var instant: MockConfiguration {
        MockConfiguration(latency: .zero, pollsUntilFinished: 0, stageTime: .zero)
    }

    /// Reads the app's launch arguments:
    /// - `-mockInstant`: no delays.
    /// - `-mockSlow`: every call and render stage takes 30 seconds, to look at loading states.
    /// - `-mockStageTime 6`: each render stage takes that many seconds, to look at a Live Activity.
    /// - `-mockFirstRun`: an empty library.
    /// - `-mockOffline books`: that call always fails as if offline. Any `Operation`'s name works.
    /// - `-mockOffline all`: there's no connection at all, whatever the phone has.
    /// - `-mockOfflineFor 20`: there's none for that many seconds, then it comes back.
    /// - `-mockOnline`: there is one, whatever the phone has.
    /// - `-mockImportRefused encrypted`: every import is refused. Any `ImportRefusal`'s name works.
    /// - `-mockLocate exact`, `choices` or `notFound`: what every locate finds.
    /// - `-mockRenderFails drawing`: every render fails at that stage. Any `RenderStage`'s name works.
    public init(launchArguments: [String]) {
        self.init()
        if launchArguments.contains("-mockInstant") {
            latency = .zero
            pollsUntilFinished = 0
            stageTime = .zero
        }
        if launchArguments.contains("-mockSlow") {
            latency = .seconds(30)
            stageTime = .seconds(30)
        }
        if let time = Self.value(after: "-mockStageTime", in: launchArguments).flatMap(Int.init) {
            stageTime = .seconds(time)
        }
        if launchArguments.contains("-mockFirstRun") {
            library = []
        }
        if launchArguments.contains("-mockOnline") { connection = .online }
        if Self.value(after: "-mockOffline", in: launchArguments) == "all" { connection = .offline }
        if let time = Self.value(after: "-mockOfflineFor", in: launchArguments).flatMap(Int.init) {
            connection = .offline(for: .seconds(time))
        }
        if let operation = Self.value(after: "-mockOffline", in: launchArguments).flatMap(Operation.init) {
            failure = Failure(operation, .offline)
        }
        if let reason = Self.value(after: "-mockImportRefused", in: launchArguments).flatMap(ImportRefusal.init) {
            failure = Failure(.importBook, .importRefused(reason))
        }
        if let stage = Self.value(after: "-mockRenderFails", in: launchArguments).flatMap(RenderStage.init) {
            renderOutcome = .failed(at: stage)
        }
        switch Self.value(after: "-mockLocate", in: launchArguments) {
        case "exact": locateResult = Fixtures.locatedExactly
        case "choices": locateResult = Fixtures.locatedChoices
        case "notFound": locateResult = .notFound
        default: break
        }
    }

    private static func value(after name: String, in arguments: [String]) -> String? {
        guard let index = arguments.firstIndex(of: name), index + 1 < arguments.count else { return nil }
        return arguments[index + 1]
    }

    public enum RenderOutcome: Sendable {
        case done
        case failed(at: RenderStage)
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
    public enum Operation: String, CaseIterable, Sendable {
        case search, details, books, add, setProgress, setStyle, importBook, locate
        case customStyles, createStyle
        case createRender, render, renderEvents, regenerate, report, moments, setFavorite, setShownImage
        case sendEvent, sendPushToken, sendLiveActivityToken
    }
}
