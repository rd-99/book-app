import SwiftUI
import UIKit

/// The page couldn't be read or looked up.
struct CaptureFailedView: View {
    let failure: CaptureFailure
    let tryAgain: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label(failure.title, systemImage: failure.systemImage)
        } description: {
            Text(failure.message)
        } actions: {
            Button("Try Again", action: tryAgain)
                .buttonStyle(.borderedProminent)
        }
    }
}

/// The reader hasn't let the app use the camera.
struct CameraDeniedView: View {
    @Environment(\.openURL) private var openURL

    var body: some View {
        ContentUnavailableView {
            Label("Camera Access Is Off", systemImage: "camera.badge.ellipsis")
        } description: {
            Text("Turn it on in Settings to point your phone at a page. Pictures never leave your phone.")
        } actions: {
            Button("Open Settings") {
                if let settings = URL(string: UIApplication.openSettingsURLString) { openURL(settings) }
            }
            .buttonStyle(.borderedProminent)
        }
    }
}
