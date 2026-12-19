import Core
import MockBackend
import SwiftUI

/// The app's one navigation stack, opening on the Library. Every pushed screen is a `Route` in
/// `path`, so a screen is reached the same way from a tap, from code and, later, from a deep link.
struct RootView: View {
    /// Kept by the scene, so going to the background and back keeps the reader's place.
    @State private var path: [Route] = []

    var body: some View {
        NavigationStack(path: $path) {
            LibraryPlaceholder()
                .navigationDestination(for: Route.self) { RouteDestination(route: $0) }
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

/// Stands in for the Library. It loads the library to show the app is wired to its services.
private struct LibraryPlaceholder: View {
    @Environment(\.libraryService) private var libraryService
    @State private var model = RootModel()

    var body: some View {
        ContentUnavailableView(
            AppInfo.name,
            systemImage: "books.vertical",
            description: Text(model.status)
        )
        .navigationTitle("Library")
        .task { await model.load(from: libraryService) }
    }
}

@MainActor @Observable final class RootModel {
    private(set) var library: Loadable<[LibraryBook]> = .idle

    var status: String {
        switch library {
        case .idle, .loading: "\(AppInfo.buildStage) · Loading the library…"
        case .loaded(let books): "\(AppInfo.buildStage) · \(books.count) books in the library"
        case .failed(let message): message
        }
    }

    func load(from service: any LibraryService) async {
        library = .loading
        do {
            library = .loaded(try await service.books())
        } catch is CancellationError {
            library = .idle
        } catch {
            library = .failed(error.localizedDescription)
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

#Preview("Failed") {
    RootView()
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .zero, failure: .init(.books, .offline))))
}
