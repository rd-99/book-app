import Core
import Synchronization

/// Forgets everything when the app closes, for previews, tests and `-mockFirstRun`.
public final class MockSettingsStore: SettingsStore {
    /// The one previews share when nothing else is injected.
    public static let shared = MockSettingsStore()

    private let style: Mutex<StyleID?>
    private let notifications = Mutex(false)
    private let hasOffered = Mutex(false)

    public init(defaultStyleID: StyleID? = nil) {
        style = Mutex(defaultStyleID)
    }

    public var defaultStyleID: StyleID? { style.withLock { $0 } }

    public func setDefaultStyle(_ id: StyleID) {
        style.withLock { $0 = id }
    }

    public var wantsNotifications: Bool { notifications.withLock { $0 } }

    public func setWantsNotifications(_ wants: Bool) {
        notifications.withLock { $0 = wants }
    }

    public var hasOfferedNotifications: Bool { hasOffered.withLock { $0 } }

    public func setHasOfferedNotifications() {
        hasOffered.withLock { $0 = true }
    }
}
