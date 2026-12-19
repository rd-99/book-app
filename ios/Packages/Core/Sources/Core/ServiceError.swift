import Foundation

/// Why a service call failed. `localizedDescription` is written for the reader.
public enum ServiceError: Error, Hashable, Sendable {
    case offline
    case notFound
    /// The server refused something the reader entered. `message` is shown next to that field.
    case invalidInput(field: InputField, message: String)
    /// The server wouldn't take the reader's EPUB.
    case importRefused(ImportRefusal)
    /// The server failed or couldn't be reached.
    case server
    /// Anything else, such as a reply the app can't read.
    case unexpected
}

/// The inputs a screen can point at when the server refuses one.
public enum InputField: Hashable, Sendable {
    case search, photo, phrase, page, chapter, position, style, tweak
}

extension ServiceError: LocalizedError {
    public var errorDescription: String? {
        switch self {
        case .offline: "You're offline. Connect to the internet and try again."
        case .notFound: "We couldn't find that. It may have been removed."
        case .invalidInput(_, let message): message
        case .importRefused(let reason): reason.message
        case .server: "Something went wrong on our side. Try again in a moment."
        case .unexpected: "Something went wrong. Try again."
        }
    }
}
