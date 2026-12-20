import Core
import Synchronization

/// Doesn't follow anything: in previews, the reader never leaves.
public struct MockRenderWatcher: RenderWatching {
    public init() {}

    public func watch(_ render: Render, at place: Place?) {}
}

/// Answers the system's question without showing it, and sends nothing.
public final class MockPushService: PushService {
    private let current: Mutex<PushPermission>
    private let answer: PushPermission

    /// - Parameter answer: What the reader says when asked.
    public init(_ permission: PushPermission = .notAsked, answer: PushPermission = .allowed) {
        current = Mutex(permission)
        self.answer = answer
    }

    public func permission() async -> PushPermission { current.withLock { $0 } }

    public func askPermission() async -> PushPermission {
        current.withLock {
            if $0 == .notAsked { $0 = answer }
            return $0
        }
    }

    public func notifyReady(_ subject: RenderSubject) async {}
}

/// Shows nothing.
public struct MockLiveActivityService: LiveActivityService {
    public init() {}

    public func start(_ subject: RenderSubject) async {}
    public func update(_ id: RenderID, to progress: RenderProgress) async {}
    public func finish(_ id: RenderID) async {}
    public func keepOnly(_ ids: Set<RenderID>) async {}
}
