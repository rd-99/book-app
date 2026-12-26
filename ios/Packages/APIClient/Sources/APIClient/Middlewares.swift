import Foundation
import HTTPTypes
import OpenAPIRuntime

/// Says who's asking. There are no accounts yet, so there's no token and nothing is sent.
struct BearerToken: ClientMiddleware {
    let token: String?

    func intercept(
        _ request: HTTPRequest, body: HTTPBody?, baseURL: URL, operationID: String,
        next: @concurrent @Sendable (HTTPRequest, HTTPBody?, URL) async throws -> (HTTPResponse, HTTPBody?)
    ) async throws -> (HTTPResponse, HTTPBody?) {
        var request = request
        if let token { request.headerFields[.authorization] = "Bearer \(token)" }
        return try await next(request, body, baseURL)
    }
}

/// Turns every refusal into an `APIRefusal`, so a service only reads the answers it hopes for.
struct RefusedResponses: ClientMiddleware {
    func intercept(
        _ request: HTTPRequest, body: HTTPBody?, baseURL: URL, operationID: String,
        next: @concurrent @Sendable (HTTPRequest, HTTPBody?, URL) async throws -> (HTTPResponse, HTTPBody?)
    ) async throws -> (HTTPResponse, HTTPBody?) {
        let (response, responseBody) = try await next(request, body, baseURL)
        guard response.status.code >= 400 else { return (response, responseBody) }
        var refusal = APIRefusal(status: response.status.code)
        if response.status == .unprocessableContent, let responseBody {
            let json = try await Data(collecting: responseBody, upTo: 1 << 20)
            if operationID == Operations.ImportBook.id {
                refusal.importReason =
                    (try? JSONDecoder().decode(Components.Schemas.ImportRefusedOut.self, from: json))?.reason
            } else {
                refusal.problems =
                    (try? JSONDecoder().decode(Components.Schemas.HTTPValidationError.self, from: json))?.detail ?? []
            }
        }
        throw refusal
    }
}

/// An answer of 400 or more.
struct APIRefusal: Error {
    let status: Int
    /// What was wrong with the request, for a 422.
    var problems: [Components.Schemas.ValidationError] = []
    /// Why the server wouldn't take the reader's EPUB, for an import's 422.
    var importReason: Components.Schemas.ImportRefusal?
}

/// Asks again when the connection drops or the server is briefly away, but only for a GET:
/// anything else may have been done already. A timeout isn't retried, since the reader has
/// waited long enough.
struct Retries: ClientMiddleware {
    static let delays: [Duration] = [.milliseconds(300), .seconds(1)]

    /// How long to wait before each new try.
    let delays: [Duration]

    func intercept(
        _ request: HTTPRequest, body: HTTPBody?, baseURL: URL, operationID: String,
        next: @concurrent @Sendable (HTTPRequest, HTTPBody?, URL) async throws -> (HTTPResponse, HTTPBody?)
    ) async throws -> (HTTPResponse, HTTPBody?) {
        guard request.method == .get else { return try await next(request, body, baseURL) }
        for delay in delays {
            do {
                let (response, responseBody) = try await next(request, body, baseURL)
                guard [502, 503, 504].contains(response.status.code) else { return (response, responseBody) }
            } catch {
                guard let error = cause(of: error) as? URLError,
                    [.networkConnectionLost, .cannotConnectToHost].contains(error.code)
                else { throw error }
            }
            try await Task.sleep(for: delay)
        }
        return try await next(request, body, baseURL)
    }
}
