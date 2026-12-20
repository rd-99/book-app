import Core
import DesignSystem
import MockBackend
import Observation
import SwiftUI

/// Offers to tell the reader when images are ready, once, after the first one they've had drawn:
/// by then they know what the wait is for.
@Observable final class NotificationOffer {
    private(set) var isShown = false

    /// Shows it, unless it's been shown before or the reader has already been asked.
    func offer(with push: any PushService, rememberingIn settings: any SettingsStore) async {
        guard !settings.hasOfferedNotifications, await push.permission() == .notAsked else { return }
        settings.setHasOfferedNotifications()
        isShown = true
    }

    func accept(with push: any PushService, rememberingIn settings: any SettingsStore) async {
        isShown = false
        settings.setWantsNotifications(await push.askPermission() == .allowed)
    }

    func decline() {
        isShown = false
    }
}

/// The offer, right under the image. Small enough that its buttons show above the bar at the bottom.
struct NotificationOfferCard: View {
    let accept: () async -> Void
    let decline: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.small) {
            Label("Want a ping when images are ready?", systemImage: "bell")
                .font(.subheadline.weight(.semibold))
            ViewThatFits(in: .horizontal) {
                HStack(spacing: Spacing.small) { buttons }
                VStack(alignment: .leading, spacing: Spacing.small) { buttons }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Spacing.medium)
        .background(.fill.tertiary, in: .rect(cornerRadius: Radius.large))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("notification-offer")
    }

    @ViewBuilder private var buttons: some View {
        Button("Notify Me") { Task { await accept() } }
            .buttonStyle(.borderedProminent)
        Button("Not Now", action: decline)
            .buttonStyle(.bordered)
    }
}

#Preview("Offer") {
    NotificationOfferCard(accept: {}, decline: {}).padding()
}

#Preview("Offer, dark") {
    NotificationOfferCard(accept: {}, decline: {}).padding().preferredColorScheme(.dark)
}

#Preview("Offer, AX5") {
    NotificationOfferCard(accept: {}, decline: {}).padding().dynamicTypeSize(.accessibility5)
}
