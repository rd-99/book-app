import Core
import Foundation
import Testing

@testable import MockBackend

struct FailureAndCancellationTests {
    @Test(arguments: MockConfiguration.Operation.allCases)
    func anyOperationCanBeMadeToFail(operation: MockConfiguration.Operation) async {
        let mock = backend { $0.failure = .init(operation, .offline) }
        await #expect(throws: ServiceError.offline) { try await call(operation, on: mock) }
    }

    @Test func onlyTheChosenOperationFails() async throws {
        let mock = backend { $0.failure = .init(.search, .server) }
        #expect(try await !mock.books().isEmpty)
    }

    @Test func aCancelledCallThrowsCancellationErrorWhileWaiting() async {
        let mock = backend { $0.latency = .seconds(60) }
        let task = Task { try await mock.books() }
        task.cancel()
        await #expect(throws: CancellationError.self) { try await task.value }
    }

    @Test func aCancelledCallThrowsCancellationErrorEvenWithoutDelay() async {
        let mock = backend { $0.failure = .init(.books, .server) }
        let task = Task {
            withUnsafeCurrentTask { $0?.cancel() }
            return try await mock.books()
        }
        await #expect(throws: CancellationError.self) { try await task.value }
    }

    @Test func launchArgumentsChooseInstantAndFirstRun() {
        let configuration = MockConfiguration(launchArguments: ["BookApp", "-mockInstant", "-mockFirstRun"])
        #expect(configuration.latency == .zero)
        #expect(configuration.library.isEmpty)
        #expect(MockConfiguration(launchArguments: ["BookApp"]).latency > .zero)
    }

    private func call(_ operation: MockConfiguration.Operation, on mock: MockBackend) async throws {
        let request = RenderRequest(bookID: dracula.id, seq: 1, styleID: anime)
        switch operation {
        case .search: _ = try await mock.search(query("dracula"))
        case .details: _ = try await mock.details(of: dracula.id)
        case .books: _ = try await mock.books()
        case .add: _ = try await mock.add(dracula.id)
        case .setProgress: _ = try await mock.setProgress(of: dracula.id, to: 1)
        case .setStyle: _ = try await mock.setStyle(of: dracula.id, to: anime)
        case .importBook: _ = try await mock.importBook(from: URL(filePath: "/Emma.epub"))
        case .locate: _ = try await mock.locate(.page("1"), in: dracula.id)
        case .customStyles: _ = try await mock.customStyles()
        case .createStyle:
            let draft = try #require(StyleDraft(name: "Charcoal", description: "Smudged charcoal on rough paper"))
            _ = try await mock.create(draft)
        case .createRender: _ = try await mock.create(request)
        case .render: _ = try await mock.render(RenderID("rnd_missing"))
        case .renderEvents: for try await _ in mock.events(for: RenderID("rnd_missing")) {}
        case .regenerate: _ = try await mock.regenerate(RenderID("rnd_missing"))
        case .report: try await mock.report(RenderID("rnd_missing"), because: .spoiler)
        case .moments: _ = try await mock.moments(of: dracula.id)
        case .setFavorite: try await mock.setFavorite(ServerMomentID("mo_missing"), to: true)
        case .setShownImage:
            try await mock.setShownImage(of: ServerMomentID("mo_missing"), to: RenderID("rnd_missing"))
        case .sendEvent:
            try await mock.send(AppEvent(.momentOpenedOffline(MomentID(bookID: dracula.id, seq: 1))))
        case .sendPushToken: try await mock.sendPushToken("a1b2")
        case .sendLiveActivityToken: try await mock.sendLiveActivityToken("a1b2", for: RenderID("rnd_missing"))
        }
    }
}
