import Core
import SwiftUI

// How screens get their services: `@Environment(\.libraryService) private var library`.
// Nothing injected means the shared mock, so previews and debug builds run with no backend.
// The live services replace these defaults in the app once they exist (build slice 8).
extension EnvironmentValues {
    @Entry public var catalogService: any CatalogService = MockBackend.shared
    @Entry public var libraryService: any LibraryService = MockBackend.shared
    @Entry public var styleService: any StyleService = MockBackend.shared
    @Entry public var importService: any ImportService = MockBackend.shared
    @Entry public var locateService: any LocateService = MockBackend.shared
    @Entry public var renderService: any RenderService = MockBackend.shared
    @Entry public var reportService: any ReportService = MockBackend.shared
    @Entry public var momentService: any MomentService = MockBackend.shared
    @Entry public var connectivityService: any ConnectivityService = MockConnection.online
    /// Whether there's a connection, kept up to date by the app for every screen.
    @Entry public var isOnline = true
    @Entry public var settingsStore: any SettingsStore = MockSettingsStore.shared
    @Entry public var renderWatcher: any RenderWatching = MockRenderWatcher()
    @Entry public var pushService: any PushService = MockPushService()
}

extension View {
    /// Uses one mock for every service, e.g. a preview's empty library or failing search.
    public func mockBackend(_ backend: MockBackend) -> some View {
        environment(\.catalogService, backend)
            .environment(\.libraryService, backend)
            .environment(\.styleService, backend)
            .environment(\.importService, backend)
            .environment(\.locateService, backend)
            .environment(\.renderService, backend)
            .environment(\.reportService, backend)
            .environment(\.momentService, backend)
            .environment(\.connectivityService, backend.connection)
            .environment(\.isOnline, backend.connection.isOnline)
    }
}
