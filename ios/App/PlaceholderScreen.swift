import Core
import SwiftUI

/// Stands in for a screen that isn't built yet.
struct PlaceholderScreen: View {
    let title: String
    let systemImage: String

    var body: some View {
        ContentUnavailableView(title, systemImage: systemImage, description: Text("This screen isn't built yet."))
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
    }
}

#Preview("Placeholder") {
    NavigationStack { PlaceholderScreen(title: "Settings", systemImage: "gearshape") }
}

#Preview("Placeholder, dark") {
    NavigationStack { PlaceholderScreen(title: "Settings", systemImage: "gearshape") }
        .preferredColorScheme(.dark)
}
