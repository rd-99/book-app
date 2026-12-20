import Core
import SharedWithWidgets
import UserNotifications

/// The phone's own notifications, sent by the app itself while iOS lets it run.
///
/// The server sends the same one once iOS has stopped the app. For a tap to work, and for the two
/// never to show together, its payload has the link under `link`, and its `apns-collapse-id` is the
/// render's id.
nonisolated public struct SystemPushService: PushService {
    public init() {}

    public func permission() async -> PushPermission {
        switch await UNUserNotificationCenter.current().notificationSettings().authorizationStatus {
        case .notDetermined: .notAsked
        case .denied: .denied
        default: .allowed
        }
    }

    public func askPermission() async -> PushPermission {
        _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])
        return await permission()
    }

    public func notifyReady(_ subject: RenderSubject) async {
        let content = UNMutableNotificationContent()
        content.title = "Your image is ready"
        content.body = [subject.bookTitle, subject.placeLabel].compactMap { $0 }.joined(separator: "\n")
        content.sound = .default
        if let link = subject.link.url { content.userInfo = [NotificationTaps.linkKey: link.absoluteString] }
        let request = UNNotificationRequest(identifier: subject.renderID.rawValue, content: content, trigger: nil)
        try? await UNUserNotificationCenter.current().add(request)
    }
}

/// Opens the Moment a tapped notification is about. It works for as long as it's kept.
public final class NotificationTaps: NSObject, UNUserNotificationCenterDelegate {
    nonisolated static let linkKey = "link"
    private let inbox: LinkInbox

    /// Make it while the app is launching, or the tap that launched it is missed.
    ///
    /// - Parameter inbox: Where to leave the Moment to open.
    public init(opening inbox: LinkInbox) {
        self.inbox = inbox
        super.init()
        UNUserNotificationCenter.current().delegate = self
    }

    public func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse)
        async
    {
        if let link = Self.link(in: response) { inbox.link = link }
    }

    /// Shown even if the app is in front: under the Lock Screen, it still counts as that. Nothing is
    /// sent while the reader is looking at the app.
    public func userNotificationCenter(
        _ center: UNUserNotificationCenter, willPresent notification: UNNotification
    ) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }

    /// What the notification that was tapped opens.
    nonisolated public static func link(in response: UNNotificationResponse) -> DeepLink? {
        let text = response.notification.request.content.userInfo[linkKey] as? String
        return text.flatMap(URL.init(string:)).flatMap(DeepLink.init)
    }
}
