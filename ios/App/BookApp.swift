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

    var body: some Scene {
        WindowGroup {
            Group {
                #if DEBUG
                    if ProcessInfo.processInfo.arguments.contains("-designSystemGallery") {
                        DesignSystemGallery()
                    } else {
                        RootView().mockBackend(backend)
                    }
                #else
                    RootView().mockBackend(backend)
                #endif
            }
            .environment(\.captureService, captureService)
            .environment(\.cameraService, cameraService)
            .tint(.brand)
        }
    }
}
