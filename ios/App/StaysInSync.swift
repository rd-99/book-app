import Core
import MockBackend
import Store
import SwiftData
import SwiftUI

/// Tells every screen whether there's a connection, and while there is one, sends the reader's
/// unsent changes and what only the app saw, and refreshes their styles.
struct StaysInSync: ViewModifier {
    @Query private var unsent: [PendingEdit]
    @Query private var unsentEvents: [PendingEvent]
    @Environment(\.connectivityService) private var connectivity
    @Environment(\.styleService) private var styleService
    @Environment(\.localStore) private var store
    @Environment(\.scenePhase) private var scenePhase
    /// Assumed until the first answer, which comes at once.
    @State private var isOnline = true

    let sender: EditSender

    func body(content: Content) -> some View {
        content
            .environment(\.isOnline, isOnline)
            .task { for await isOnline in connectivity.updates() { self.isOnline = isOnline } }
            .task(id: attempt) { if attempt.canSend { await sender.start() } }
            .task(id: isOnline) {
                guard isOnline, let styles = try? await styleService.customStyles() else { return }
                try? await store.replaceCustomStyles(with: styles)
            }
    }

    /// Changes with each edit or event, and when the connection or the app comes back: the times to send.
    private var attempt: Attempt {
        let waiting = Set(unsent.map(\.revision) + unsentEvents.map(\.id))
        return Attempt(canSend: isOnline && scenePhase == .active && !waiting.isEmpty, waiting: waiting)
    }

    private struct Attempt: Hashable {
        let canSend: Bool
        let waiting: Set<UUID>
    }
}
