import Core
import Observation
import Store

/// The Settings screen's state. Each change is saved as it's made.
@Observable final class SettingsModel {
    var defaultStyleID: StyleID { didSet { settings.setDefaultStyle(defaultStyleID) } }
    /// What the system allows. Nil until it's answered.
    private(set) var pushPermission: PushPermission?
    private var wantsNotifications: Bool { didSet { settings.setWantsNotifications(wantsNotifications) } }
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

    /// Whether the reader is told when an image is ready: they want it, and the system allows it.
    var isNotifying: Bool { wantsNotifications && pushPermission == .allowed }

    /// The reader can change it in the iPhone's Settings, so it's looked up each time they come back.
    func refreshPermission(from push: any PushService) async {
        pushPermission = await push.permission()
    }

    /// Turning it on asks for permission, the first time.
    func setNotifying(_ isOn: Bool, with push: any PushService) async {
        if isOn { pushPermission = await push.askPermission() }
        wantsNotifications = isOn && pushPermission == .allowed
    }

    func addStyle() {
        newStyle = NewStyleModel()
    }
}
