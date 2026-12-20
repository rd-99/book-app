import Capture
import Core
import Fixtures
import MockBackend
import SwiftUI

/// The Capture screen in one state.
private struct CapturePreview: View {
    var phase = CaptureFlowModel.Phase.scanning
    var access = CameraAccess.allowed
    var connection = MockConnection.online

    var body: some View {
        NavigationStack {
            CaptureFlowView(model: CaptureFlowModel(bookID: Fixtures.dracula.id, phase: phase))
        }
        .environment(\.cameraService, MockCameraService(access: access))
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .zero, connection: connection)))
    }
}

/// A test page, captured.
private struct CapturedPreview: View {
    @State private var page: PageImage?

    var body: some View {
        ZStack {
            if let page { CapturePreview(phase: .captured(page)) }
        }
        .task { page = try? await PageImage.decode(Data(contentsOf: Fixtures.testPages[0].imageURL)) }
    }
}

#Preview("Scanning") {
    CapturePreview()
}

#Preview("Scanning, dark, AX5") {
    CapturePreview().preferredColorScheme(.dark).dynamicTypeSize(.accessibility5)
}

#Preview("Text detected") {
    CapturePreview(phase: .textDetected)
}

#Preview("Text detected, dark") {
    CapturePreview(phase: .textDetected).preferredColorScheme(.dark)
}

#Preview("Captured") {
    CapturedPreview()
}

#Preview("Captured, dark") {
    CapturedPreview().preferredColorScheme(.dark)
}

#Preview("Connection lost during a lookup") {
    CapturePreview(phase: .failed(CaptureFailure(ServiceError.offline)))
}

#Preview("Connection lost during a lookup, dark") {
    CapturePreview(phase: .failed(CaptureFailure(ServiceError.offline))).preferredColorScheme(.dark)
}

#Preview("Offline") {
    CapturePreview(connection: .offline)
}

#Preview("Offline, dark") {
    CapturePreview(connection: .offline).preferredColorScheme(.dark)
}

#Preview("Offline, AX5") {
    CapturePreview(connection: .offline).dynamicTypeSize(.accessibility5)
}

#Preview("No text") {
    CapturePreview(phase: .failed(CaptureFailure(CaptureError.noText)))
}

#Preview("Camera denied") {
    CapturePreview(access: .denied)
}

#Preview("Camera denied, dark") {
    CapturePreview(access: .denied).preferredColorScheme(.dark)
}
