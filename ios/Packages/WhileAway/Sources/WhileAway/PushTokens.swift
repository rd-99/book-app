import Core
import Foundation
import UIKit

/// Gives the server the phone's push token, so that it can tell the reader an image is ready when
/// iOS has stopped the app. Each token is sent once, and again only when iOS changes it.
@MainActor public final class PushTokens {
    private let service: any PushTokenService
    private let push: any PushService
    private static let sentKey = "sentPushToken"

    public init(service: any PushTokenService, push: any PushService) {
        self.service = service
        self.push = push
    }

    /// Asks iOS for the token, which the app delegate gets. Call it whenever the app is opened,
    /// because a token can change. Not before the reader has allowed notifications.
    public func refresh() async {
        guard await push.permission() == .allowed else { return }
        UIApplication.shared.registerForRemoteNotifications()
    }

    public func received(_ token: Data) async {
        let token = token.hexadecimal
        guard UserDefaults.standard.string(forKey: Self.sentKey) != token else { return }
        // If it fails, iOS hands the token over again the next time the app is opened.
        guard (try? await service.sendPushToken(token)) != nil else { return }
        UserDefaults.standard.set(token, forKey: Self.sentKey)
    }
}

extension Data {
    /// How APNs wants a token written.
    nonisolated var hexadecimal: String { map { String(format: "%02x", $0) }.joined() }
}
