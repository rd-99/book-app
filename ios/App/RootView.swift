import Core
import Library
import MockBackend
import SharedWithWidgets
import Store
import StylePicker
import SwiftUI

/// The app's one navigation stack, opening on the Library. Every pushed screen is a `Route` in
/// `path`, so a screen is reached the same way from a tap, from code and from a deep link.
struct RootView: View {
    /// Kept by the scene, so going to the background and back keeps the reader's place.
    @State private var path: [Route]
    /// The screens opened without the reader walking there, at launch or by a link, which may be
    /// of something that's gone.
    @State private var opened: [Route]
    /// Goes up when a link opens Capture, for a fresh scanner even if one was in use.
    @State private var capturesOpened = 0
    private let inbox: LinkInbox

    @Environment(\.libraryService) private var library
    @Environment(\.renderService) private var renders
    @Environment(\.localStore) private var store
    @Environment(\.settingsStore) private var settings
    @State private var isPickingStyle = false

    /// - Parameters:
    ///   - launchPath: The screens to open with, on top of the Library, unless a link says otherwise.
    ///   - inbox: Where links from outside the app arrive.
    init(launchPath: [Route] = [], inbox: LinkInbox = LinkInbox()) {
        self.inbox = inbox
        let launchPath = inbox.link?.path(currentBook: LastCapture.load()?.bookID) ?? launchPath
        _opened = State(initialValue: launchPath)
        _path = State(initialValue: launchPath)
    }

    var body: some View {
        NavigationStack(path: $path) {
            LibraryView(bookAdded: offerStyles)
                .navigationDestination(for: Route.self) { route in
                    RouteDestination(route: route, capturesOpened: capturesOpened) { path.append($0) }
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
        .onOpenURL { url in if let link = DeepLink(url) { inbox.link = link } }
        .onChange(of: inbox.link, initial: true) { _, link in if let link { open(link) } }
        .task(id: opened) { await leaveWhatIsMissing() }
    }

    private func open(_ link: DeepLink) {
        inbox.link = nil
        isPickingStyle = false
        guard !link.isShown(by: path.last) else { return }
        if link == .capture { capturesOpened += 1 }
        path = link.path(currentBook: LastCapture.load()?.bookID)
        opened = path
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

    /// Goes back to the Library if the app opened on a book or an image that's no longer there.
    private func leaveWhatIsMissing() async {
        for route in opened where await isMissing(route) {
            if case .bookHome(let bookID) = route, LastCapture.load()?.bookID == bookID { LastCapture.forget() }
            if !Task.isCancelled, path.starts(with: opened) { path = [] }
            return
        }
    }

    /// Not, unless it's certain: without a connection, what's on the phone still shows.
    private func isMissing(_ route: Route) async -> Bool {
        switch route {
        case .bookHome(let bookID):
            guard let books = try? await library.books() else { return false }
            return !books.contains { $0.id == bookID }
        case .moment(let renderID):
            if (try? await store.hasImage(renderID)) == true { return false }
            do {
                _ = try await renders.render(renderID)
                return false
            } catch {
                return error as? ServiceError == .notFound
            }
        default: return false
        }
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
