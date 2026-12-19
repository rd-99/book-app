import AVFoundation
import SwiftUI

public protocol CameraService: Sendable {
    /// Whether the app may use the camera. Asks the reader the first time.
    func requestAccess() async -> CameraAccess
}

public enum CameraAccess: Sendable {
    case allowed
    /// The reader said no, or the device doesn't let them choose. Only Settings can change it.
    case denied
}

public struct DeviceCameraService: CameraService {
    public init() {}

    public func requestAccess() async -> CameraAccess {
        #if targetEnvironment(simulator)
            // No camera and nothing to ask for; test pages stand in for it.
            .allowed
        #else
            await AVCaptureDevice.requestAccess(for: .video) ? .allowed : .denied
        #endif
    }
}

public struct MockCameraService: CameraService {
    public var access: CameraAccess

    public init(access: CameraAccess = .allowed) {
        self.access = access
    }

    public func requestAccess() async -> CameraAccess { access }
}

extension EnvironmentValues {
    /// A mock in previews; the app sets the real one.
    @Entry public var cameraService: any CameraService = MockCameraService()
}
