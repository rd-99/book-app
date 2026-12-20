import Core

/// The phone's copy of what the server has. The server stays the source of truth: the books are
/// replaced by its answer whenever there is one.
public protocol LocalStore: Sendable {
    /// The reader's books when they were last loaded, most recently changed first. Empty if they
    /// never were.
    func books() async throws -> [LibraryBook]
    /// Replaces the books with the server's.
    func replaceBooks(with books: [LibraryBook]) async throws
    /// Adds or updates one book.
    func save(_ book: LibraryBook) async throws

    /// The reader's own styles when they were last loaded, oldest first.
    func customStyles() async throws -> [ArtStyle]
    /// Replaces them with the server's.
    func replaceCustomStyles(with styles: [ArtStyle]) async throws
    /// Adds one that was just made.
    func save(_ style: ArtStyle) async throws

    /// Keeps a finished image as part of the Moment at its place. One that isn't done is ignored.
    func save(_ render: Render, at place: Place) async throws

    /// Makes a change of the reader's. One to something that isn't kept is ignored.
    func apply(_ edit: ReaderEdit) async throws

    /// Forgets everything.
    func wipe() async throws
}
