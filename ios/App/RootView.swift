import Core
import MockBackend
import SwiftUI

/// Placeholder root screen until the Library slice replaces it. It loads the library to show
/// the app is wired to its services.
struct RootView: View {
    @Environment(\.libraryService) private var libraryService
    @State private var model = RootModel()

    var body: some View {
        ContentUnavailableView(
            AppInfo.name,
            systemImage: "books.vertical",
            description: Text(model.status)
        )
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
