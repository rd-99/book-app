import Core
import Fixtures
import Testing

@testable import MockBackend

struct RenderTests {
    let request = RenderRequest(bookID: dracula.id, seq: 120, styleID: anime, tweak: Tweak("Make it  NIGHT"))

    @Test func aRenderGoesFromQueuedThroughRunningToDone() async throws {
        let mock = backend { $0.pollsUntilFinished = 2 }
        let created = try await mock.create(request)
        #expect(created.status == .queued)
        #expect(created.tweak == "make it night")
        #expect(try await mock.render(created.id).status == .queued)
        #expect(try await mock.render(created.id).status == .running)
        let done = try await mock.render(created.id)
        #expect(done.status == .done(imageURL: Fixtures.sceneURLs[0]))
        #expect(try await mock.render(created.id) == done)
    }

    @Test func aRenderCanFail() async throws {
        let mock = backend { $0.renderOutcome = .failed(at: .drawing) }
        let render = try await finish(try await mock.create(request), on: mock)
        #expect(render.status == .failed)
    }

    @Test func theSameRequestAfterItsDoneComesBackDone() async throws {
        let mock = backend()
        let first = try await finish(try await mock.create(request), on: mock)
        #expect(try await mock.create(request) == first)
    }

    @Test func regenerateDrawsTheNextVariant() async throws {
        let mock = backend()
        let first = try await finish(try await mock.create(request), on: mock)
        let second = try await mock.regenerate(first.id)
        let third = try await mock.regenerate(first.id)
        #expect([second.variant, third.variant] == [1, 2])
        #expect(second.status == .queued)
        let done = try await finish(second, on: mock)
        #expect(done.status == .done(imageURL: Fixtures.sceneURLs[1]))
    }

    @Test func anUnknownRenderIsNotFound() async {
        await #expect(throws: ServiceError.notFound) { try await backend().render(RenderID("rnd_missing")) }
    }
}
