import Core
import Foundation
import SwiftData

/// The store in SwiftData. A `StoreWriter` does the work off the main thread, and every `@Query` in
/// a view picks the changes up.
public struct SwiftDataStore: LocalStore {
    public let modelContainer: ModelContainer
    /// Made in a detached task, because a context belongs to the thread it's made on: made with the
    /// app, that would be the main one.
    let writer: Task<StoreWriter, Never>

    private init(modelContainer: ModelContainer) {
        self.modelContainer = modelContainer
        writer = Task.detached { StoreWriter(modelContainer: modelContainer) }
    }

    /// Kept between launches.
    ///
    /// - Parameter emptied: Whether to forget what was kept before.
    public static func onDisk(emptied: Bool = false) -> SwiftDataStore {
        let configuration = ModelConfiguration("BookApp", schema: schema)
        if !emptied, let container = try? ModelContainer(for: schema, configurations: configuration) {
            return SwiftDataStore(modelContainer: container)
        }
        // Asked to, or it's a file this version can't read. It's only a copy, so start again.
        for suffix in ["", "-shm", "-wal"] {
            try? FileManager.default.removeItem(atPath: configuration.url.path(percentEncoded: false) + suffix)
        }
        guard let container = try? ModelContainer(for: schema, configurations: configuration) else { return inMemory() }
        return SwiftDataStore(modelContainer: container)
    }

    /// Gone when the app closes, for previews, tests and `-mockFirstRun`.
    public static func inMemory() -> SwiftDataStore {
        let configuration = ModelConfiguration(schema: schema, isStoredInMemoryOnly: true)
        do {
            return SwiftDataStore(modelContainer: try ModelContainer(for: schema, configurations: configuration))
        } catch {
            fatalError("The store's models don't fit together: \(error)")
        }
    }

    private static let schema = Schema([
        CachedBook.self, CachedStyle.self, SavedMoment.self, SavedImage.self, PendingEdit.self, PendingEvent.self,
    ])

    public func books() async throws -> [LibraryBook] { try await writer.value.books() }

    public func replaceBooks(with books: [LibraryBook]) async throws -> [LibraryBook] {
        try await writer.value.replaceBooks(with: books)
    }

    public func save(_ book: LibraryBook) async throws -> LibraryBook { try await writer.value.save(book) }

    public func saveProgress(of book: LibraryBook) async throws { try await writer.value.saveProgress(of: book) }

    public func customStyles() async throws -> [ArtStyle] { try await writer.value.customStyles() }

    public func replaceCustomStyles(with styles: [ArtStyle]) async throws {
        try await writer.value.replaceCustomStyles(with: styles)
    }

    public func save(_ style: ArtStyle) async throws { try await writer.value.save(style) }

    public func save(_ render: Render, at place: Place) async throws {
        try await writer.value.save(render, at: place)
    }

    public func replaceMoments(of bookID: BookID, with moments: [ServerMoment], askedAt: Date) async throws {
        try await writer.value.replaceMoments(of: bookID, with: moments, askedAt: askedAt)
    }

    public func serverID(of id: MomentID) async throws -> ServerMomentID? { try await writer.value.serverID(of: id) }

    public func hasImage(_ id: RenderID) async throws -> Bool { try await writer.value.hasImage(id) }

    public func apply(_ edit: ReaderEdit) async throws { try await writer.value.apply(edit) }

    public func unsentEdits() async throws -> [UnsentEdit] { try await writer.value.unsentEdits() }

    public func settle(_ unsent: UnsentEdit) async throws { try await writer.value.settle(unsent) }

    public func save(_ event: AppEvent) async throws { try await writer.value.save(event) }

    public func unsentEvents() async throws -> [AppEvent] { try await writer.value.unsentEvents() }

    public func settle(_ event: AppEvent) async throws { try await writer.value.settle(event) }

    /// How many images are kept.
    public func imageCount() async throws -> Int { try await writer.value.imageCount() }

    /// The Moments in every book, for the mock.
    public func moments() async throws -> [ServerMoment] { try await writer.value.moments() }

    public func wipe() async throws { try await writer.value.wipe() }
}
