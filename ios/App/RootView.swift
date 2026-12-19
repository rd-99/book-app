import Core
import Library
import MockBackend
import SwiftUI

/// The app's one navigation stack, opening on the Library. Every pushed screen is a `Route` in
/// `path`, so a screen is reached the same way from a tap, from code and, later, from a deep link.
struct RootView: View {
    /// Kept by the scene, so going to the background and back keeps the reader's place.
    @State private var path: [Route] = []

    var body: some View {
        NavigationStack(path: $path) {
            LibraryView()
                .navigationDestination(for: Route.self) { route in
                    RouteDestination(route: route) { path.append($0) }
                }
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) {
                        NavigationLink(value: Route.settings) {
                            Label("Settings", systemImage: "gearshape")
                        }
                    }
                }
        }
    }
}

#Preview("Library") {
    RootView()
        .mockBackend(MockBackend(configuration: .instant))
}

#Preview("First run, dark") {
    RootView()
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .zero, library: [])))
        .preferredColorScheme(.dark)
}
