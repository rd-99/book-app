import Core
import Observation

/// The Settings screen's state. Each change is saved as it's made.
@Observable final class SettingsModel {
    var defaultStyleID: StyleID { didSet { settings.setDefaultStyle(defaultStyleID) } }
    var wantsNotifications: Bool { didSet { settings.setWantsNotifications(wantsNotifications) } }
    /// Whether the sheet for the default style is up.
    var isPickingStyle = false

    private let settings: any SettingsStore

    init(_ settings: any SettingsStore) {
        self.settings = settings
        defaultStyleID = settings.styleID(for: nil)
        wantsNotifications = settings.wantsNotifications
    }

    var defaultStyleName: String { ArtStyle.name(of: defaultStyleID) }
}
