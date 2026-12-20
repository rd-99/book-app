import Core
import Observation

/// Where everything outside the app leaves the screen it wants opened. The app's `RootView` opens
/// it, as soon as there is one after a cold launch.
@MainActor @Observable public final class LinkInbox {
    /// The latest, until it's been opened.
    public var link: DeepLink?

    public init() {}
}
