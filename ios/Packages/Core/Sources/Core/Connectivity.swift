import Network

/// Whether the phone has a connection.
public protocol ConnectivityService: Sendable {
    /// Whether there is one now, then each time that changes. Ends when its task is cancelled.
    func updates() -> AsyncStream<Bool>
}

extension ConnectivityService {
    /// Whether there is one now. Nil if the task is cancelled before there's an answer.
    public func current() async -> Bool? {
        for await isOnline in updates() { return isOnline }
        return nil
    }
}

/// The phone's own connection. Having one doesn't promise that the server can be reached.
public struct NetworkConnectivity: ConnectivityService {
    public init() {}

    public func updates() -> AsyncStream<Bool> {
        AsyncStream { continuation in
            let task = Task {
                var last: Bool?
                for await path in NWPathMonitor() {
                    let isOnline = path.status == .satisfied
                    if isOnline != last { continuation.yield(isOnline) }
                    last = isOnline
                }
                continuation.finish()
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
