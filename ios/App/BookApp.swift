import Core
import SwiftUI

@main
struct BookApp: App {
    var body: some Scene {
        WindowGroup {
            RootView()
        }
    }
}

/// Placeholder root screen until the Library slice replaces it.
struct RootView: View {
    var body: some View {
        ContentUnavailableView(
            AppInfo.name,
            systemImage: "books.vertical",
            description: Text(AppInfo.buildStage)
        )
    }
}

#Preview {
    RootView()
}

#Preview("Dark") {
    RootView()
        .preferredColorScheme(.dark)
}
