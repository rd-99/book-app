import Capture
import Core
import DesignSystem
import Foundation
import MockBackend
import SwiftUI

@main
struct BookApp: App {
    /// The services every screen uses. The mock in every build until the live services exist
    /// (build slice 8); `-mockInstant` and `-mockFirstRun` change how it behaves.
    private let backend = MockBackend(
        configuration: MockConfiguration(launchArguments: ProcessInfo.processInfo.arguments)
    )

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

    var body: some Scene {
        WindowGroup {
            Group {
                #if DEBUG
                    if ProcessInfo.processInfo.arguments.contains("-designSystemGallery") {
                        DesignSystemGallery()
                    } else {
                        RootView(launchPath: launchPath).mockBackend(backend)
                    }
                #else
                    RootView(launchPath: launchPath).mockBackend(backend)
                #endif
            }
            .environment(\.captureService, captureService)
            .environment(\.cameraService, cameraService)
            .environment(\.settingsStore, settings)
            .tint(.brand)
        }
    }
}
