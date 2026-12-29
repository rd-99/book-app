import APIClient
import AppIntents
import Capture
import Core
import DesignSystem
import Foundation
import ImageLoading
import MockBackend
import SharedWithWidgets
import Store
import SwiftUI
import WhileAway

@main
struct BookApp: App {
    @UIApplicationDelegateAdaptor private var delegate: AppDelegate

    /// The services that aren't live yet (build slice 8), and without `-useLiveServices` all of
    /// them. `-mockInstant` and `-mockFirstRun` change how it behaves.
    private let backend: MockBackend
    /// The real server, with `-useLiveServices`.
    private let server: LiveBackend?
    /// From the server when there is one, otherwise from the mock.
    private let catalog: any CatalogService
    private let library: any LibraryService
    private let styles: any StyleService
    private let importer: any ImportService
    private let locate: any LocateService
    private let renders: any RenderService
    private let reports: any ReportService
    private let moments: any MomentService

    /// What the reader has seen before. A first run has none, however often it's repeated, and
    /// `-emptyCache` forgets it.
    private let store: SwiftDataStore
    private let images: CachingImageService
    /// Sends what the reader changed and what only the app saw, once there's a connection.
    private let sender: EditSender
    private let connectivity: any ConnectivityService

    /// Reading a page happens on the device, so this is the real one even while the server is a mock.
    private let captureService = VisionCaptureService()
    private let cameraService: any CameraService =
        ProcessInfo.processInfo.arguments.contains("-mockCameraDenied")
        ? MockCameraService(access: .denied) : DeviceCameraService()

    /// A first run starts with no choices made, however often it's repeated.
    private let settings: any SettingsStore =
        ProcessInfo.processInfo.arguments.contains("-mockFirstRun") ? MockSettingsStore() : SavedSettingsStore()

    /// Chosen once, so the first screen is right from the first frame.
    private let launchPath = LastCapture.launchPath(after: .load())

    /// Where the control, Siri and taps outside the app leave the screen to open.
    private let inbox: LinkInbox
    /// Follows images being drawn after the reader has left them, or the app.
    private let watcher: RenderWatcher
    /// The phone's own even on the mock backend, like the camera.
    private let push = SystemPushService()
    private let notificationTaps: NotificationTaps
    private let pushTokens: PushTokens
    @Environment(\.scenePhase) private var scenePhase

    init() {
        let arguments = ProcessInfo.processInfo.arguments
        let isFirstRun = arguments.contains("-mockFirstRun")
        let isEmptied = arguments.contains("-emptyCache")
        let store = isFirstRun ? .inMemory() : SwiftDataStore.onDisk(emptied: isEmptied)
        self.store = store
        let configuration = MockConfiguration(launchArguments: arguments)
        // The mock's images are files in the app, which would load without a connection.
        images = CachingImageService(files: .inCaches(emptied: isEmptied)) { url in
            if configuration.connection?.isOnline == false { throw ServiceError.offline }
            return try await CachingImageService.download(url)
        }
        connectivity = configuration.connection ?? NetworkConnectivity()
        // The mock forgets everything when the app closes. The store doesn't, so it reminds it.
        let backend = MockBackend(
            configuration: configuration,
            recall: {
                MockMemory(
                    library: (try? await store.books()) ?? [],
                    styles: (try? await store.customStyles()) ?? [],
                    imagesDrawn: (try? await store.imageCount()) ?? 0,
                    moments: (try? await store.moments()) ?? []
                )
            })
        self.backend = backend
        let server = LiveServer.requested(by: arguments)
        self.server = server
        catalog = server ?? backend
        let library: any LibraryService = server ?? backend
        self.library = library
        styles = server ?? backend
        importer = server ?? backend
        locate = server ?? backend
        let renders: any RenderService = server ?? backend
        self.renders = renders
        reports = server ?? backend
        let moments: any MomentService = server ?? backend
        self.moments = moments
        let inbox = LinkInbox()
        self.inbox = inbox
        AppDependencyManager.shared.add(dependency: inbox)
        notificationTaps = NotificationTaps(opening: inbox)
        watcher = RenderWatcher(
            renders: renders, store: store, images: images, settings: settings, push: push,
            activities: ActivityKitService(tokens: backend))
        pushTokens = PushTokens(service: backend, push: push)
        sender = EditSender(store: store, library: library, moments: moments, events: server ?? backend)
        delegate.inbox = inbox
        delegate.pushTokens = pushTokens
        if let count = MockMoments.count(in: arguments) {
            Task { for moment in MockMoments.make(count) { try? await store.save(moment.render, at: moment.place) } }
        }
    }

    var body: some Scene {
        WindowGroup {
            Group {
                #if DEBUG
                    if ProcessInfo.processInfo.arguments.contains("-designSystemGallery") {
                        DesignSystemGallery()
                    } else {
                        root
                    }
                #else
                    root
                #endif
            }
            .store(store)
            .environment(\.imageService, images)
            .environment(\.captureService, captureService)
            .environment(\.cameraService, cameraService)
            .environment(\.settingsStore, settings)
            .environment(\.renderWatcher, watcher)
            .environment(\.pushService, push)
            .task(id: scenePhase) {
                guard scenePhase == .active else { return }
                await watcher.readerIsBack()
                await pushTokens.refresh()
            }
            .task { if let server { await LiveServer.check(server) } }
            .tint(.brand)
        }
    }

    private var root: some View {
        RootView(launchPath: launchPath, inbox: inbox)
            .modifier(StaysInSync(sender: sender))
            // Before the mock, or its own would win: the value set closest to the view is the one used.
            .environment(\.catalogService, catalog)
            .environment(\.libraryService, library)
            .environment(\.styleService, styles)
            .environment(\.importService, importer)
            .environment(\.locateService, locate)
            .environment(\.renderService, renders)
            .environment(\.reportService, reports)
            .environment(\.momentService, moments)
            .environment(\.connectivityService, connectivity)
            .mockBackend(backend)
    }
}
