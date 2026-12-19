import Core
import Synchronization

/// Forgets everything when the app closes, for previews, tests and `-mockFirstRun`.
public final class MockSettingsStore: SettingsStore {
    /// The one previews share when nothing else is injected.
    public static let shared = MockSettingsStore()

    private let style: Mutex<StyleID?>

    public init(defaultStyleID: StyleID? = nil) {
        style = Mutex(defaultStyleID)
    }

    public var defaultStyleID: StyleID? { style.withLock { $0 } }

    public func setDefaultStyle(_ id: StyleID) {
        style.withLock { $0 = id }
    }
}
