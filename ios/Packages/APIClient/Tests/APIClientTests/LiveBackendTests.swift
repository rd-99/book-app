import Core
import Foundation
import Testing
@testable import APIClient

/// What every live service relies on: each answer and failure becomes the right `ServiceError`.
struct LiveBackendTests {
    private static let healthy = StubServer.Answer.reply(200, #"{"status": "ok"}"#)

    /// The 422 the server sends for one refused field.
    private static func refusing(_ location: String, _ message: String) -> StubServer.Answer {
        .reply(422, #"{"detail": [{"type": "value_error", "loc": \#(location), "msg": "\#(message)", "input": 1}]}"#)
    }

    private static func add(_ backend: LiveBackend, textField: InputField? = nil) async throws {
        _ = try await backend.answer(textField: textField) {
            try await $0.addToLibrary(body: .json(.init(BookID("bk_1")))).created
        }
    }

    @Test(arguments: ["", "/", "/base/"])
    func aGoodAnswerIsRead(path: String) async throws {
        let server = StubServer(Self.healthy)
        try await server.backend(path: path).checkHealth()
        let base = path == "/base/" ? "/base" : ""
        #expect(server.requests.map(\.url?.absoluteString) == ["http://\(server.host):8000\(base)/healthz"])
    }

    @Test func aQueryIsSentAsTyped() async throws {
        let server = StubServer(.reply(200, #"{"books": []}"#))
        _ = try await server.backend().answer { try await $0.searchCatalog(query: .init(q: "crème & 50%")).ok }
        let query = server.requests.first?.url.flatMap { URLComponents(url: $0, resolvingAgainstBaseURL: false) }
        #expect(query?.queryItems == [URLQueryItem(name: "q", value: "crème & 50%")])
    }

    @Test(arguments: [
        (400, ServiceError.unexpected), (401, .unexpected), (403, .unexpected), (404, .notFound), (408, .server),
        (409, .unexpected), (422, .unexpected), (429, .server), (500, .server), (502, .server), (503, .server),
        // Not what this call answers, or not JSON the app knows.
        (204, .unexpected), (200, .unexpected),
    ])
    func eachStatusIsAnError(status: Int, expected: ServiceError) async throws {
        let server = StubServer(.reply(status))
        await #expect(throws: expected) { try await server.backend().checkHealth() }
    }

    @Test(arguments: [
        (URLError.Code.notConnectedToInternet, ServiceError.offline), (.dataNotAllowed, .offline),
        (.timedOut, .server), (.cannotConnectToHost, .server), (.networkConnectionLost, .server),
        (.cannotFindHost, .server), (.appTransportSecurityRequiresSecureConnection, .server),
    ])
    func eachNetworkFailureIsAnError(code: URLError.Code, expected: ServiceError) async throws {
        let server = StubServer(.failure(code))
        await #expect(throws: expected) { try await server.backend().checkHealth() }
    }

    @Test(arguments: [
        (#"["query", "q"]"#, InputField.search), (#"["body", "seq"]"#, .position),
        (#"["body", "furthest_seq"]"#, .position), (#"["body", "style_id"]"#, .style),
        (#"["body", "style", "style_id"]"#, .style), (#"["body", "tweak"]"#, .tweak),
        (#"["body", "chapter_id"]"#, .chapter), (#"["body", "text"]"#, .phrase),
    ])
    func aRefusedFieldKeepsItsMessage(location: String, field: InputField) async throws {
        let server = StubServer(Self.refusing(location, "Value error, not a position in this book"))
        await #expect(throws: ServiceError.invalidInput(field: field, message: "not a position in this book")) {
            try await Self.add(server.backend(), textField: .phrase)
        }
    }

    /// A field the reader didn't fill in is the app's mistake, not theirs.
    @Test(arguments: [#"["body"]"#, #"["body", "book_id"]"#, #"["body", "text"]"#])
    func aRefusalOfSomethingTheReaderDidntEnterIsUnexpected(location: String) async throws {
        let server = StubServer(Self.refusing(location, "Field required"))
        await #expect(throws: ServiceError.unexpected) { try await Self.add(server.backend()) }
    }

    @Test(arguments: [StubServer.Answer.reply(503), .failure(.networkConnectionLost)])
    func aGetIsRetriedUntilItWorks(first: StubServer.Answer) async throws {
        let server = StubServer(first, first, Self.healthy)
        try await server.backend().checkHealth()
        #expect(server.requests.count == 3)
    }

    @Test(arguments: [
        StubServer.Answer.reply(500), .reply(404), .failure(.timedOut), .failure(.notConnectedToInternet),
    ])
    func aFailureThatWouldOnlyRepeatIsntRetried(answer: StubServer.Answer) async throws {
        let server = StubServer(answer, Self.healthy)
        await #expect(throws: ServiceError.self) { try await server.backend().checkHealth() }
        #expect(server.requests.count == 1)
    }

    @Test(arguments: [StubServer.Answer.reply(503), .failure(.networkConnectionLost)])
    func aChangeIsNeverSentTwice(answer: StubServer.Answer) async throws {
        let server = StubServer(answer)
        await #expect(throws: ServiceError.server) { try await Self.add(server.backend()) }
        #expect(server.requests.count == 1)
    }

    @Test(.timeLimit(.minutes(1)))
    func aCancelledTaskCancelsItsRequest() async throws {
        let server = StubServer(.silence)
        let backend = try server.backend()
        let task = Task { try await backend.checkHealth() }
        while server.requests.isEmpty { try await Task.sleep(for: .milliseconds(5)) }
        task.cancel()
        await #expect(throws: CancellationError.self) { try await task.value }
        while server.cancellations == 0 { try await Task.sleep(for: .milliseconds(5)) }
        #expect(server.requests.count == 1)
    }

    @Test(arguments: [(nil, nil), ("abc", "Bearer abc")] as [(String?, String?)])
    func theTokenIsSentOnceThereIsOne(token: String?, header: String?) async throws {
        let server = StubServer(Self.healthy)
        try await server.backend(token: token).checkHealth()
        #expect(server.requests.first?.value(forHTTPHeaderField: "Authorization") == header)
    }

    @Test(arguments: [
        ("https://api.example.com", true, true), ("http://localhost:8000", true, false),
        ("http://my-mac.local:8000", true, false), ("http://192.168.1.10:8000", false, false),
        ("http://api.example.com", false, false), ("http://evil.local.example.com", false, false),
        ("localhost:8000", false, false), ("", false, false),
    ])
    func onlyHTTPSOrAMacNearbyIsAServer(address: String, inDebug: Bool, inRelease: Bool) {
        #expect((ServerAddress(address, allowsLocalHTTP: true) != nil) == inDebug)
        #expect((ServerAddress(address, allowsLocalHTTP: false) != nil) == inRelease)
    }
}
