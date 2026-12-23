import APIClient
import Foundation
import os

/// The real server, for builds that use it. Each live service replaces its mock where `BookApp`
/// hands the services out; until one exists, all this does is check that the server answers.
enum LiveServer {
    private static let log = Logger(subsystem: "app.bookapp", category: "server")

    /// The server when it's asked for, or nil to stay on the mock. Only debug builds can ask:
    /// - `-useLiveServices`: use the server the project names (`API_BASE_URL` in `project.yml`).
    /// - `-apiBaseURL http://my-mac.local:8000`: use this one instead, e.g. from an iPhone.
    static func requested(by arguments: [String]) -> LiveBackend? {
        #if DEBUG
            guard arguments.contains("-useLiveServices") else { return nil }
            let address =
                arguments.firstIndex(of: "-apiBaseURL").flatMap { arguments.dropFirst($0 + 1).first }
                ?? Bundle.main.object(forInfoDictionaryKey: "APIBaseURL") as? String ?? ""
            guard let server = ServerAddress(address, allowsLocalHTTP: true) else {
                // Carrying on with the mock would look like it worked.
                fatalError("Can't use the server \"\(address)\": use https, or http to localhost or a .local name")
            }
            log.info("Using the server at \(server.url, privacy: .public)")
            return LiveBackend(server: server)
        #else
            return nil
        #endif
    }

    static func check(_ server: LiveBackend) async {
        do {
            try await server.checkHealth()
            log.info("The server answers")
        } catch is CancellationError {
        } catch {
            log.error("The server doesn't answer: \(String(describing: error), privacy: .public)")
        }
    }
}
