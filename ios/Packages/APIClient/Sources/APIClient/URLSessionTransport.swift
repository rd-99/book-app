import Foundation
import HTTPTypes
import HTTPTypesFoundation
import OpenAPIRuntime

/// Carries the generated client's requests over a `URLSession`.
struct URLSessionTransport: ClientTransport {
    let session: URLSession
    /// For importing a book, which takes the server longer than anything else.
    let importSession: URLSession

    func send(
        _ request: HTTPRequest, body: HTTPBody?, baseURL: URL, operationID: String
    ) async throws -> (HTTPResponse, HTTPBody?) {
        guard let server = URLComponents(url: baseURL, resolvingAgainstBaseURL: true), let host = server.encodedHost
        else { throw URLError(.badURL) }
        var request = request
        request.scheme = server.scheme
        request.authority = server.port.map { "\(host):\($0)" } ?? host
        // The request's path starts with "/", so a server address may end with one or not.
        let base = server.percentEncodedPath
        request.path = (base.hasSuffix("/") ? String(base.dropLast()) : base) + (request.path ?? "/")

        let session = operationID == Operations.ImportBook.id ? importSession : session
        let (data, response) =
            if let body {
                try await session.upload(for: request, from: Data(collecting: body, upTo: .max))
            } else {
                try await session.data(for: request)
            }
        return (response, HTTPBody(data))
    }
}
