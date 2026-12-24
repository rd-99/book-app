import Core
import Foundation
import OpenAPIRuntime

/// The real server, the counterpart of `MockBackend`. Each service protocol is added in an
/// extension that only maps: everything about the network, retries and errors is here once.
///
/// A call belongs to the task that makes it, so it's cancelled when that task's screen goes away.
public struct LiveBackend: Sendable {
    private let client: Client
    /// How long to wait between asking how a render is going.
    let pollDelays: [Duration]

    public init(server: ServerAddress) {
        self.init(server: server, session: URLSession(configuration: .api))
    }

    init(
        server: ServerAddress, session: URLSession, token: String? = nil, retryDelays: [Duration] = Retries.delays,
        pollDelays: [Duration] = LiveBackend.pollDelays
    ) {
        self.pollDelays = pollDelays
        client = Client(
            serverURL: server.url,
            configuration: Configuration(dateTranscoder: .api),
            transport: URLSessionTransport(session: session),
            // Outermost first: each retry has the token, and only the last answer becomes an error.
            middlewares: [BearerToken(token: token), RefusedResponses(), Retries(delays: retryDelays)]
        )
    }

    /// Whether the server answers. For checking the setup; screens find out from their own calls.
    public func checkHealth() async throws {
        _ = try await answer { try await $0.getHealth().ok }
    }

    /// Makes a call through the generated client. Throws only a `ServiceError`, or
    /// `CancellationError` when the task is cancelled.
    ///
    /// - Parameter textField: What the reader typed, for a call that sends it as `text`.
    func answer<Value>(
        textField: InputField? = nil, _ call: (Client) async throws -> Value
    ) async throws -> Value {
        do {
            return try await call(client)
        } catch {
            throw serviceError(for: error, textField: textField)
        }
    }
}

extension URLSessionConfiguration {
    /// Nothing is cached here: the app keeps what it needs in its own store.
    static var api: URLSessionConfiguration {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.urlCache = nil
        configuration.timeoutIntervalForRequest = 15  // without a byte either way
        configuration.timeoutIntervalForResource = 300  // in all, for a large EPUB on a slow connection
        return configuration
    }
}
