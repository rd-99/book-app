import AppIntents
import SharedWithWidgets
import SwiftUI
import WidgetKit

@main
struct Widgets: WidgetBundle {
    var body: some Widget {
        CapturePageControl()
        RenderLiveActivity()
    }
}

/// "Capture Page" for Control Center, the Lock Screen and the Action button.
struct CapturePageControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: "app.bookapp.capture-page") {
            ControlWidgetButton(action: CapturePageIntent()) {
                Label("Capture Page", systemImage: "camera.viewfinder")
            }
        }
        .displayName("Capture Page")
        .description("Opens the scanner for the book you're reading.")
    }
}
