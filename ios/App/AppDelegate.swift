import Core
import SharedWithWidgets
import UIKit
import WhileAway

/// What SwiftUI has no way to get: the push token, and the link the app was launched with.
///
/// It gets the link before the first screen is drawn, so that the app opens on what it's for.
/// SwiftUI's `onOpenURL` only has it afterwards, and changing screens during the first one's
/// transition leaves the navigation bar stuck.
final class AppDelegate: NSObject, UIApplicationDelegate {
    var inbox: LinkInbox?
    var pushTokens: PushTokens?

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken token: Data) {
        Task { await pushTokens?.received(token) }
    }

    func application(
        _ application: UIApplication, configurationForConnecting session: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        let tapped = options.notificationResponse.flatMap(NotificationTaps.link)
        if let link = options.urlContexts.first.flatMap({ DeepLink($0.url) }) ?? tapped { inbox?.link = link }
        return UISceneConfiguration(name: nil, sessionRole: session.role)
    }
}
