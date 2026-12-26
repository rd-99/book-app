import Foundation
import Synchronization
@testable import APIClient

/// A server that isn't there: a `URLSession` whose requests are answered from a script, so the
/// whole client runs without a network.
struct StubServer {
    enum Answer {
        case reply(Int, String = "{}")
        case failure(URLError.Code)
        /// Nothing, until the request is cancelled.
        case silence
    }

    let host = "stub-\(UUID().uuidString.lowercased()).local"

    /// Gives the answers in order, then the last one again and again.
    init(_ answers: Answer...) {
        StubProtocol.servers.withLock { $0[host] = StubProtocol.Server(answers: answers) }
    }

    /// What was asked, in order.
    var requests: [URLRequest] { StubProtocol.servers.withLock { $0[host]?.requests ?? [] } }
    /// What was sent with each of them, byte for byte; empty for a request without a body.
    var sent: [Data] { StubProtocol.servers.withLock { $0[host]?.sent ?? [] } }
    /// The same as text, and JSON without its spacing.
    var bodies: [String] { sent.map(StubProtocol.compact) }
    /// How many requests were dropped before their answer.
    var cancellations: Int { StubProtocol.servers.withLock { $0[host]?.cancellations ?? 0 } }

    func backend(path: String = "", token: String? = nil) throws -> LiveBackend {
        guard let server = ServerAddress("http://\(host):8000\(path)", allowsLocalHTTP: true) else {
            throw URLError(.badURL)
        }
        return LiveBackend(
            server: server, session: Self.session(.api), importSession: Self.session(.apiImport), token: token,
            retryDelays: [.zero, .zero], pollDelays: [.milliseconds(1)])
    }

    private static func session(_ configuration: URLSessionConfiguration) -> URLSession {
        configuration.protocolClasses = [StubProtocol.self]
        return URLSession(configuration: configuration)
    }
}

private final class StubProtocol: URLProtocol {
    struct Server {
        var answers: [StubServer.Answer]
        var requests: [URLRequest] = []
        var sent: [Data] = []
        var cancellations = 0
    }

    /// By host, so tests can run at the same time.
    static let servers = Mutex<[String: Server]>([:])

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        guard let url = request.url, let host = url.host() else { return }
        let body = Self.body(of: request)
        let answer = Self.servers.withLock { servers -> StubServer.Answer? in
            servers[host]?.requests.append(request)
            servers[host]?.sent.append(body)
            guard let answers = servers[host]?.answers else { return nil }
            if answers.count > 1 { servers[host]?.answers.removeFirst() }
            return answers.first
        }
        switch answer {
        case .reply(let status, let json):
            guard
                let response = HTTPURLResponse(
                    url: url, statusCode: status, httpVersion: nil, headerFields: ["Content-Type": "application/json"])
            else { return }
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: Data(json.utf8))
            client?.urlProtocolDidFinishLoading(self)
        case .failure(let code):
            client?.urlProtocol(self, didFailWithError: URLError(code))
        case .silence, nil:
            isWaiting = true
        }
    }

    /// By now a `URLSession` has turned the body into a stream.
    private static func body(of request: URLRequest) -> Data {
        guard let stream = request.httpBodyStream else { return Data() }
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while case let count = stream.read(&buffer, maxLength: buffer.count), count > 0 {
            data.append(contentsOf: buffer[..<count])
        }
        return data
    }

    static func compact(_ data: Data) -> String {
        guard let json = try? JSONSerialization.jsonObject(with: data),
            let compact = try? JSONSerialization.data(withJSONObject: json, options: .sortedKeys)
        else { return String(decoding: data, as: UTF8.self) }
        return String(decoding: compact, as: UTF8.self)
    }

    private var isWaiting = false

    override func stopLoading() {
        guard isWaiting, let host = request.url?.host() else { return }
        Self.servers.withLock { $0[host]?.cancellations += 1 }
    }
}
