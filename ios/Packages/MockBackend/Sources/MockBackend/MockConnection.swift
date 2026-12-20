import Core

/// A pretend connection: there, gone, or back after a while. While it's gone, every call to the
/// mock fails as if offline.
public struct MockConnection: ConnectivityService {
    public static let online = MockConnection(returns: .now)
    public static let offline = MockConnection(returns: nil)

    /// Nil if it never does.
    private let returns: ContinuousClock.Instant?

    private init(returns: ContinuousClock.Instant?) {
        self.returns = returns
    }

    /// Gone from now, for this long.
    public static func offline(for time: Duration) -> MockConnection {
        MockConnection(returns: .now + time)
    }

    public var isOnline: Bool { returns.map { $0 <= .now } ?? false }

    public func updates() -> AsyncStream<Bool> {
        AsyncStream { continuation in
            let isOnline = isOnline
            continuation.yield(isOnline)
            guard !isOnline, let returns else { return }
            let task = Task {
                try await Task.sleep(until: returns)
                continuation.yield(true)
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}
