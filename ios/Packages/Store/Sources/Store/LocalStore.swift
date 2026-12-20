import Core

/// The phone's copy of what the server has, and the reader's changes on their way there. The server
/// stays the source of truth: its books replace these, except for what it hasn't been sent yet.
public protocol LocalStore: Sendable {
    /// The reader's books when they were last loaded, most recently changed first. Empty if they
    /// never were.
    func books() async throws -> [LibraryBook]
    /// Replaces the books with the server's. Returns them with the reader's unsent changes.
    @discardableResult func replaceBooks(with books: [LibraryBook]) async throws -> [LibraryBook]
    /// Adds or updates one book as the server has it. Returns it with the reader's unsent changes.
    @discardableResult func save(_ book: LibraryBook) async throws -> LibraryBook
    /// Saves a book whose progress was just set on the server, dropping any older unsent change to it.
    func saveProgress(of book: LibraryBook) async throws

    /// The reader's own styles when they were last loaded, oldest first.
    func customStyles() async throws -> [ArtStyle]
    /// Replaces them with the server's.
    func replaceCustomStyles(with styles: [ArtStyle]) async throws
    /// Adds one that was just made.
    func save(_ style: ArtStyle) async throws

    /// Keeps a finished image as part of the Moment at its place. One that isn't done is ignored.
    func save(_ render: Render, at place: Place) async throws
    /// Whether this image is kept.
    func hasImage(_ id: RenderID) async throws -> Bool

    /// Makes a change of the reader's, and keeps it to send to the server. One that changes nothing,
    /// or something that isn't kept, is ignored.
    func apply(_ edit: ReaderEdit) async throws
    /// The changes the server doesn't have yet, oldest first.
    func unsentEdits() async throws -> [UnsentEdit]
    /// Forgets a change that's been dealt with, unless the same thing was changed again meanwhile.
    func settle(_ unsent: UnsentEdit) async throws

    /// Forgets everything.
    func wipe() async throws
}
