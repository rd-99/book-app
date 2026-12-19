import Foundation

/// The reader's choices, kept on the device.
public protocol SettingsStore: Sendable {
    /// The style new images are drawn in. Nil until the reader has been asked to pick one.
    var defaultStyleID: StyleID? { get }
    func setDefaultStyle(_ id: StyleID)
}

/// Keeps settings between launches.
public struct SavedSettingsStore: SettingsStore {
    private static let styleKey = "defaultStyle"

    public init() {}

    public var defaultStyleID: StyleID? {
        UserDefaults.standard.string(forKey: Self.styleKey).map { StyleID($0) }
    }

    public func setDefaultStyle(_ id: StyleID) {
        UserDefaults.standard.set(id.rawValue, forKey: Self.styleKey)
    }
}
