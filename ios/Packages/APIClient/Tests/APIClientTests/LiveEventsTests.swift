import Core
import Foundation
import Testing

@testable import APIClient

/// Telling the server what only the app sees. The answer has no body, so there's no recording of one.
struct LiveEventsTests {
    private static let id = "3F2504E0-4F89-41D3-9A0C-0305E82C3301"

    private func event() throws -> AppEvent {
        AppEvent(
            .momentOpenedOffline(MomentID(bookID: BookID("bk_zb2n3t2erk"), seq: 112)),
            id: try #require(UUID(uuidString: Self.id)), occurredAt: Date(timeIntervalSince1970: 1_798_538_400.25))
    }

    @Test func anEventSaysWhatHappenedWhenAndWhereAndNothingElse() async throws {
        let server = StubServer(.reply(204, ""))
        try await server.backend().send(try event())
        #expect(server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" } == ["POST /v1/events"])
        let sent = try #require(server.sent.first)
        let body = try #require(try JSONSerialization.jsonObject(with: sent) as? NSDictionary)
        let expected: NSDictionary = [
            "id": Self.id, "name": "moment_opened_offline", "occurred_at": "2026-12-29T10:00:00.250Z",
            "props": ["book_id": "bk_zb2n3t2erk", "seq": 112],
        ]
        #expect(body == expected)
    }

    @Test func anEventSentAgainIsTheSame() async throws {
        let server = StubServer(.reply(503), .reply(204, ""))
        let (backend, event) = (try server.backend(), try event())
        await #expect(throws: ServiceError.server) { try await backend.send(event) }
        try await backend.send(event)
        #expect(server.sent.count == 2)
        #expect(server.sent.first == server.sent.last)
    }

    @Test(arguments: [
        (StubServer.Answer.reply(404), ServiceError.notFound), (.reply(422), .unexpected), (.reply(503), .server),
        (.failure(.notConnectedToInternet), .offline), (.failure(.cannotConnectToHost), .server),
    ])
    func anEventThatFailsSaysWhetherToTryAgain(answer: StubServer.Answer, error: ServiceError) async throws {
        let server = StubServer(answer)
        let (backend, event) = (try server.backend(), try event())
        await #expect(throws: error) { try await backend.send(event) }
        #expect(server.requests.count == 1)
    }
}
