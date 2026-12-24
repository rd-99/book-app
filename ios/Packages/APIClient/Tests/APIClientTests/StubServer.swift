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
    /// The JSON sent with each of them, without its spacing; empty for a request without any.
    var bodies: [String] { StubProtocol.servers.withLock { $0[host]?.bodies ?? [] } }
    /// How many requests were dropped before their answer.
    var cancellations: Int { StubProtocol.servers.withLock { $0[host]?.cancellations ?? 0 } }

    func backend(path: String = "", token: String? = nil) throws -> LiveBackend {
        let configuration = URLSessionConfiguration.api
        configuration.protocolClasses = [StubProtocol.self]
        guard let server = ServerAddress("http://\(host):8000\(path)", allowsLocalHTTP: true) else {
            throw URLError(.badURL)
        }
        return LiveBackend(
            server: server, session: URLSession(configuration: configuration), token: token,
            retryDelays: [.zero, .zero], pollDelays: [.milliseconds(1)])
    }
}

private final class StubProtocol: URLProtocol {
    struct Server {
        var answers: [StubServer.Answer]
        var requests: [URLRequest] = []
        var bodies: [String] = []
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
            servers[host]?.bodies.append(body)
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
    private static func body(of request: URLRequest) -> String {
        guard let stream = request.httpBodyStream else { return "" }
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while case let count = stream.read(&buffer, maxLength: buffer.count), count > 0 {
            data.append(contentsOf: buffer[..<count])
        }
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
