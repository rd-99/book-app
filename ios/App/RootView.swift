import Core
import Library
import MockBackend
import Store
import StylePicker
import SwiftUI

/// The app's one navigation stack, opening on the Library. Every pushed screen is a `Route` in
/// `path`, so a screen is reached the same way from a tap, from code and, later, from a deep link.
struct RootView: View {
    /// Kept by the scene, so going to the background and back keeps the reader's place.
    @State private var path: [Route]
    private let launchPath: [Route]

    @Environment(\.libraryService) private var library
    @Environment(\.settingsStore) private var settings
    @State private var isPickingStyle = false

    /// - Parameter launchPath: The screens to open with, on top of the Library.
    init(launchPath: [Route] = []) {
        self.launchPath = launchPath
        _path = State(initialValue: launchPath)
    }

    var body: some View {
        NavigationStack(path: $path) {
            LibraryView(bookAdded: offerStyles)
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
        .sheet(isPresented: $isPickingStyle) { StylePickerView() }
        .onChange(of: path) { _, path in remember(path) }
        .task { await leaveMissingBook() }
    }

    /// After a new reader's first book, asks which style they'd like. Only once.
    private func offerStyles() {
        if settings.defaultStyleID == nil { isPickingStyle = true }
    }

    /// Notes the book being captured, for the next launch. Opening straight to Capture doesn't
    /// count as using the book until the reader goes on from there.
    private func remember(_ path: [Route]) {
        for case .capture(let bookID) in path { LastCapture(bookID: bookID, date: .now).save() }
    }

    /// Goes back to the Library if the app opened on a book that's no longer in it.
    private func leaveMissingBook() async {
        guard case .capture(let bookID)? = launchPath.last, let books = try? await library.books(),
            !books.contains(where: { $0.id == bookID })
        else { return }
        LastCapture.forget()
        if path.starts(with: launchPath) { path = [] }
    }
}

#Preview("Library") {
    RootView()
        .mockBackend(MockBackend(configuration: .instant))
        .store(.inMemory())
}

#Preview("First run, dark") {
    RootView()
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .zero, library: [])))
        .store(.inMemory())
        .preferredColorScheme(.dark)
}
