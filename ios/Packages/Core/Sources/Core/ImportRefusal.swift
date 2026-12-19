/// Why the server wouldn't import a reader's file (PRODUCT.md §7 "Bring your own book"). Nothing
/// is kept from a refused file.
public enum ImportRefusal: String, CaseIterable, Hashable, Sendable {
    case notEPUB
    /// Copy-protected (DRM).
    case encrypted
    case tooLarge
    /// An EPUB, but we couldn't find a story with chapters in it.
    case unreadable

    /// Written for the reader.
    var message: String {
        switch self {
        case .notEPUB: "This file isn't an EPUB. Choose a book in EPUB format."
        case .encrypted: "This book is copy-protected, so we can't read it. Choose a copy without DRM."
        case .tooLarge: "This file is too large to import."
        case .unreadable: "We couldn't find chapters in this file. Try another copy of the book."
        }
    }
}
