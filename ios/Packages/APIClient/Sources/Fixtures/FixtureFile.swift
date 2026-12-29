import Foundation

/// The saved API responses in Resources. They were recorded from the real server (with made-up
/// text under public-domain titles), so keep them exactly as the API sends them.
package enum FixtureFile: String, CaseIterable, Sendable {
    case catalogSearch = "catalog-search"
    case bookDracula = "book-dracula"
    case bookPride = "book-pride"
    case library
    /// The reply to adding a book.
    case libraryAdded = "library-added"
    /// The reply to setting a book's style.
    case libraryChanged = "library-changed"
    /// The built-in styles, then two of the reader's own.
    case styles
    /// The reply to making the first of those two.
    case styleCreated = "style-created"
    /// The reply to importing a new book.
    case bookImported = "book-imported"
    /// The reply to importing a copy-protected one.
    case importRefused = "import-refused"
    case locateHigh = "locate-high"
    case locateMedium = "locate-medium"
    case locateLow = "locate-low"
    case locateChapter = "locate-chapter"
    case renderQueued = "render-queued"
    case renderRunning = "render-running"
    case renderDone = "render-done"
    case renderFailed = "render-failed"
    /// Two places in a book: one image of the first, three of the second.
    case moments
    /// The reply to making the second a favorite and choosing which image stands for it.
    case momentChanged = "moment-changed"

    package var json: Data {
        do {
            return try Data(contentsOf: Bundle.module.requiredURL(rawValue, "json"))
        } catch {
            fatalError("Can't read the fixture \(rawValue).json: \(error)")
        }
    }
}

extension Bundle {
    func requiredURL(_ name: String, _ fileExtension: String) -> URL {
        guard let url = url(forResource: name, withExtension: fileExtension) else {
            fatalError("The Fixtures package has no \(name).\(fileExtension)")
        }
        return url
    }
}
