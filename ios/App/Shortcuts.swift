import AppIntents
import SharedWithWidgets

/// What Siri, Shortcuts, Spotlight and the Action button offer without any setup.
struct Shortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: CapturePageIntent(),
            phrases: ["Capture a page in \(.applicationName)", "Capture page with \(.applicationName)"],
            shortTitle: "Capture Page",
            systemImageName: "camera.viewfinder"
        )
    }
}
