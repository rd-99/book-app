import SwiftUI
import UIKit

/// The page couldn't be read or looked up.
struct CaptureFailedView: View {
    let failure: CaptureFailure
    let tryAgain: () -> Void

    var body: some View {
        CenteredScroll {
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
}

/// There's no connection. The scanner comes back by itself when there is.
struct CaptureOfflineView: View {
    var body: some View {
        CenteredScroll {
            ContentUnavailableView(
                "You're Offline", systemImage: "wifi.slash",
                description: Text(
                    "Finding your place in the book needs a connection. Your books and Moments are still here."))
        }
        .accessibilityIdentifier("capture-offline")
    }
}

/// The reader hasn't let the app use the camera.
struct CameraDeniedView: View {
    @Environment(\.openURL) private var openURL

    var body: some View {
        CenteredScroll {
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
}

/// Centered, and scrolls when large text makes it taller than the screen.
private struct CenteredScroll<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        ScrollView { content }
            .defaultScrollAnchor(.center, for: .alignment)
            .scrollBounceBehavior(.basedOnSize)
    }
}
