import Foundation

/// The reader's choices, kept on the device.
public protocol SettingsStore: Sendable {
    /// The style new images are drawn in. Nil until the reader has been asked to pick one.
    var defaultStyleID: StyleID? { get }
    func setDefaultStyle(_ id: StyleID)
    /// Whether to tell the reader when an image is ready.
    var wantsNotifications: Bool { get }
    func setWantsNotifications(_ wants: Bool)
    /// Whether the app has offered to, after the reader's first image. It only does once.
    var hasOfferedNotifications: Bool { get }
    func setHasOfferedNotifications()
}

extension SettingsStore {
    /// The style a new image is drawn in: the book's own, else the reader's default, else the
    /// first one. The Moment screen can still switch it for one image.
    public func styleID(for bookStyle: StyleID?) -> StyleID {
        bookStyle ?? defaultStyleID ?? ArtStyle.standard.id
    }
}

/// Keeps settings between launches.
public struct SavedSettingsStore: SettingsStore {
    private static let styleKey = "defaultStyle"
    private static let notificationsKey = "wantsNotifications"
    private static let offeredKey = "hasOfferedNotifications"

    public init() {}

    public var defaultStyleID: StyleID? {
        UserDefaults.standard.string(forKey: Self.styleKey).map { StyleID($0) }
    }

    public func setDefaultStyle(_ id: StyleID) {
        UserDefaults.standard.set(id.rawValue, forKey: Self.styleKey)
    }

    public var wantsNotifications: Bool { UserDefaults.standard.bool(forKey: Self.notificationsKey) }

    public func setWantsNotifications(_ wants: Bool) {
        UserDefaults.standard.set(wants, forKey: Self.notificationsKey)
    }

    public var hasOfferedNotifications: Bool { UserDefaults.standard.bool(forKey: Self.offeredKey) }

    public func setHasOfferedNotifications() {
        UserDefaults.standard.set(true, forKey: Self.offeredKey)
    }
}
