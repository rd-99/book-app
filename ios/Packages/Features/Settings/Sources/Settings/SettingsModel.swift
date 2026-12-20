import Core
import Observation
import Store

/// The Settings screen's state. Each change is saved as it's made.
@Observable final class SettingsModel {
    var defaultStyleID: StyleID { didSet { settings.setDefaultStyle(defaultStyleID) } }
    var wantsNotifications: Bool { didSet { settings.setWantsNotifications(wantsNotifications) } }
    /// The form for a new style, when it's up.
    var newStyle: NewStyleModel?
    /// Whether the sheet for the default style is up.
    var isPickingStyle = false

    private let settings: any SettingsStore

    init(_ settings: any SettingsStore) {
        self.settings = settings
        defaultStyleID = settings.styleID(for: nil)
        wantsNotifications = settings.wantsNotifications
    }

    /// Gets the reader's own styles from the server. Those kept on the phone stay if it fails.
    func refreshStyles(from service: any StyleService, into store: any LocalStore) async {
        guard let styles = try? await service.customStyles() else { return }
        try? await store.replaceCustomStyles(with: styles)
    }

    func addStyle() {
        newStyle = NewStyleModel()
    }
}
