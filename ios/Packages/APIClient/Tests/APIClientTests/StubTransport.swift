import Foundation
import HTTPTypes
import OpenAPIRuntime
@testable import APIClient

/// Answers every request with the same JSON, so the generated client runs without a network.
struct StubTransport: ClientTransport {
    let json: String

    func send(
        _ request: HTTPRequest, body: HTTPBody?, baseURL: URL, operationID: String
    ) async throws -> (HTTPResponse, HTTPBody?) {
        (HTTPResponse(status: .ok, headerFields: [.contentType: "application/json"]), HTTPBody(json))
    }
}

extension Client {
    static func answering(_ json: String) -> Client {
        Client(
            serverURL: URL(filePath: "/"),
            configuration: Configuration(dateTranscoder: .api),
            transport: StubTransport(json: json)
        )
    }
}
