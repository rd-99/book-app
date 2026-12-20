import ActivityKit
import Core
import CoreGraphics
import Foundation
import SharedWithWidgets

/// Live Activities on the Lock Screen and in the Dynamic Island. Does nothing when the reader has
/// turned them off: the notification is what's left.
nonisolated public struct ActivityKitService: LiveActivityService {
    private let tokens: any PushTokenService

    /// - Parameter tokens: Where the server learns how to update each one.
    public init(tokens: any PushTokenService) {
        self.tokens = tokens
    }

    public func start(_ subject: RenderSubject) async {
        guard ActivityAuthorizationInfo().areActivitiesEnabled, activity(for: subject.renderID) == nil else { return }
        let attributes = RenderActivityAttributes(subject)
        let content = content(.init(step: .waiting))
        // Without the push entitlement iOS may refuse the first, and the app can still update it.
        guard
            let activity = (try? Activity.request(attributes: attributes, content: content, pushType: .token))
                ?? (try? Activity.request(attributes: attributes, content: content))
        else { return }
        Task { await sendTokens(of: activity) }
    }

    /// Sends its token, and any that replaces it, until the Live Activity ends.
    private func sendTokens(of activity: Activity<RenderActivityAttributes>) async {
        var sent: Data?
        for await token in activity.pushTokenUpdates where token != sent {
            let id = RenderID(activity.attributes.renderID)
            if (try? await tokens.sendLiveActivityToken(token.hexadecimal, for: id)) != nil { sent = token }
        }
    }

    public func update(_ id: RenderID, to progress: RenderProgress) async {
        guard let activity = activity(for: id) else { return }
        switch progress {
        case .drawing(let stage): await activity.update(content(.init(step: .init(stage))))
        case .failed: await activity.update(content(.init(step: .failed)))
        case .lostTouch: await activity.update(content(.init(step: .lostTouch)))
        case .ready(let image):
            var picture: String?
            if let image { picture = await RenderPictures.save(image) }
            await activity.update(content(.init(step: .ready, picture: picture)))
        }
    }

    public func finish(_ id: RenderID) async {
        await activity(for: id)?.end(nil, dismissalPolicy: .after(.now + Self.timeOnLockScreen))
    }

    public func keepOnly(_ ids: Set<RenderID>) async {
        for activity in Activity<RenderActivityAttributes>.activities
        where !ids.contains(RenderID(activity.attributes.renderID)) {
            await activity.end(nil, dismissalPolicy: .immediate)
        }
        let kept = Activity<RenderActivityAttributes>.activities.compactMap(\.content.state.picture)
        await RenderPictures.removeAll(except: Set(kept))
    }

    private func activity(for id: RenderID) -> Activity<RenderActivityAttributes>? {
        Activity<RenderActivityAttributes>.activities.first { $0.attributes.renderID == id.rawValue }
    }

    /// A drawing that's had no news for a while goes stale, which the Live Activity says: iOS has
    /// stopped the app, and it can't find out how it's going.
    private func content(
        _ state: RenderActivityAttributes.ContentState
    ) -> ActivityContent<RenderActivityAttributes.ContentState> {
        ActivityContent(state: state, staleDate: state.step.isDrawing ? .now + Self.timeUntilStale : nil)
    }

    private static let timeUntilStale: TimeInterval = 60
    private static let timeOnLockScreen: TimeInterval = 60 * 60
}
