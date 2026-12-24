import Core
import Foundation
import Testing

@testable import APIClient
@testable import Fixtures

/// Asking for an image, and following it by asking how it's going.
struct LiveRenderTests {
    private static let id = RenderID("rn_wpzgnqnahe")
    private static let imageURL = URL(string: "http://localhost:8000/img/renders/1.png")

    private static func reply(
        _ status: String, code: Int = 200, variant: Int = 0, image: String? = nil
    ) -> StubServer.Answer {
        let image = image.map { "\"\($0)\"" } ?? "null"
        return .reply(
            code,
            """
            {"render_id": "\(id.rawValue)", "book_id": "bk_zb2n3t2erk", "seq": 112, "style_id": "st_anime",
             "tweak": "make it night", "variant": \(variant), "status": "\(status)", "image_url": \(image)}
            """)
    }

    private static let queued = reply("queued")
    private static let running = reply("running")
    private static let failed = reply("failed")
    private static let done = reply("done", image: "http://localhost:8000/img/renders/1.png")

    private static let request = RenderRequest(
        bookID: Fixtures.dracula.id, seq: 112, styleID: StyleID("st_anime"), tweak: Tweak("Make it  night"))

    private static func events(from server: StubServer) async throws -> [RenderEvent] {
        var events: [RenderEvent] = []
        for try await event in try server.backend().events(for: id) { events.append(event) }
        return events
    }

    private static func calls(to server: StubServer) -> [String] {
        server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" }
    }

    // MARK: Asking

    @Test func aNewImageIsQueued() async throws {
        let server = StubServer(Self.reply("queued", code: 202))
        let render = try await server.backend().create(Self.request)
        #expect(render == Fixtures.queuedRender)
        #expect(Self.calls(to: server) == ["POST /v1/renders"])
        #expect(
            server.bodies == [
                #"{"book_id":"bk_zb2n3t2erk","seq":112,"style_id":"st_anime","tweak":"Make it  night"}"#
            ])
    }

    @Test func anImageDrawnBeforeIsDoneAtOnce() async throws {
        let server = StubServer(Self.done)
        let render = try await server.backend().create(Self.request)
        #expect(render.status == .done(imageURL: try #require(Self.imageURL)))
        #expect(server.requests.count == 1)
    }

    @Test(arguments: [(202, "queued"), (200, "done")])
    func regeneratingGivesTheNextVariant(code: Int, status: String) async throws {
        let image = status == "done" ? "http://localhost:8000/img/renders/2.png" : nil
        let server = StubServer(Self.reply(status, code: code, variant: 1, image: image))
        #expect(try await server.backend().regenerate(Self.id).variant == 1)
        #expect(Self.calls(to: server) == ["POST /v1/renders/rn_wpzgnqnahe/regenerate"])
    }

    @Test(arguments: [("seq", InputField.position), ("tweak", .tweak), ("style_id", .style)])
    func aRefusalSaysWhatWasWrong(refused: String, field: InputField) async throws {
        let problem = #"{"type":"value_error","loc":["body","\#(refused)"],"msg":"not allowed","input":"x"}"#
        let backend = try StubServer(.reply(422, #"{"detail":[\#(problem)]}"#)).backend()
        await #expect(throws: ServiceError.invalidInput(field: field, message: "not allowed")) {
            try await backend.create(Self.request)
        }
    }

    // MARK: Following

    @Test func eachStepIsSentOnceUpToTheImage() async throws {
        let server = StubServer(Self.queued, Self.queued, Self.running, Self.running, Self.running, Self.done)
        let imageURL = try #require(Self.imageURL)
        #expect(
            try await Self.events(from: server) == [
                .stage(.waiting), .stage(.drawing), .completed(imageURL: imageURL),
            ])
        #expect(Self.calls(to: server) == Array(repeating: "GET /v1/renders/rn_wpzgnqnahe", count: 6))
    }

    @Test func aRenderThatFailsEndsWithIt() async throws {
        let server = StubServer(Self.queued, Self.running, Self.failed)
        #expect(try await Self.events(from: server) == [.stage(.waiting), .stage(.drawing), .failed])
        #expect(server.requests.count == 3)
    }

    @Test func aRenderThatIsOverSendsOnlyItsLastEvent() async throws {
        let imageURL = try #require(Self.imageURL)
        #expect(try await Self.events(from: StubServer(Self.done)) == [.completed(imageURL: imageURL)])
        #expect(try await Self.events(from: StubServer(Self.failed)) == [.failed])
    }

    /// A rate limit puts a render back in the server's queue.
    @Test func aRenderCanGoBackToWaiting() async throws {
        let server = StubServer(Self.running, Self.queued, Self.failed)
        #expect(try await Self.events(from: server) == [.stage(.drawing), .stage(.waiting), .failed])
    }

    @Test func aDroppedConnectionIsAskedAgain() async throws {
        let server = StubServer(Self.queued, .failure(.networkConnectionLost), Self.failed)
        #expect(try await Self.events(from: server) == [.stage(.waiting), .failed])
    }

    @Test(arguments: [
        (StubServer.Answer.reply(404), ServiceError.notFound), (.reply(500), .server),
        (.failure(.notConnectedToInternet), .offline), (Self.reply("done"), .unexpected),
    ])
    func losingTheServerEndsTheStreamWithAnError(answer: StubServer.Answer, error: ServiceError) async throws {
        await #expect(throws: error) { try await Self.events(from: StubServer(Self.queued, answer)) }
    }

    @Test(.timeLimit(.minutes(1)))
    func cancellingStopsAsking() async throws {
        let server = StubServer(Self.running)
        let task = Task { try await Self.events(from: server) }
        while server.requests.count < 3 { try await Task.sleep(for: .milliseconds(5)) }
        task.cancel()
        _ = await task.result
        // One may have been on its way when it was cancelled.
        try await Task.sleep(for: .milliseconds(50))
        let asked = server.requests.count
        try await Task.sleep(for: .milliseconds(200))
        #expect(server.requests.count == asked)
    }
}
