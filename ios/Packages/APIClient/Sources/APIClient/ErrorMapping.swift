import Core
import Foundation
import OpenAPIRuntime

// Everything that can go wrong with a call → Core's `ServiceError`. The only place that does it.

/// What went wrong, without the generated client's wrapping.
func cause(of error: any Error) -> any Error {
    (error as? ClientError)?.underlyingError ?? error
}

/// The error to show, or `CancellationError`, which nobody should see.
///
/// - Parameter textField: What the reader typed, for a call that sends it as `text`.
func serviceError(for error: any Error, textField: InputField?) -> any Error {
    switch cause(of: error) {
    case is CancellationError: CancellationError()
    case let error as URLError: serviceError(for: error)
    case let refusal as APIRefusal: serviceError(for: refusal, textField: textField)
    case let error as ServiceError: error
    default: ServiceError.unexpected  // most likely a reply the app can't read
    }
}

private func serviceError(for error: URLError) -> any Error {
    switch error.code {
    case .cancelled: CancellationError()
    case .notConnectedToInternet, .dataNotAllowed, .internationalRoamingOff: ServiceError.offline
    // The phone has a connection, so it's the server that can't be reached or is too slow.
    default: ServiceError.server
    }
}

private func serviceError(for refusal: APIRefusal, textField: InputField?) -> ServiceError {
    switch refusal.status {
    case 404: return .notFound
    case 422:
        if let reason = refusal.importReason { return .importRefused(ImportRefusal(reason)) }
        for problem in refusal.problems {
            guard let name = problem.loc.last?.value1, let field = InputField(apiName: name, textField: textField)
            else { continue }
            return .invalidInput(field: field, message: problem.readerMessage)
        }
        return .unexpected
    case 408, 429, 500...: return .server
    default: return .unexpected
    }
}

extension InputField {
    /// Nil for a field the reader didn't fill in, so a mistake of the app's isn't blamed on them.
    fileprivate init?(apiName: String, textField: InputField?) {
        switch apiName {
        case "q": self = .search
        case "chapter_id", "point": self = .chapter
        case "seq", "furthest_seq": self = .position
        case "style_id": self = .style
        case "tweak": self = .tweak
        // `input` is the kind of place they gave, e.g. a page number for a book without any.
        case "text", "input":
            guard let textField else { return nil }
            self = textField
        default: return nil
        }
    }
}

extension ImportRefusal {
    fileprivate init(_ reason: Components.Schemas.ImportRefusal) {
        switch reason {
        case .notEpub: self = .notEPUB
        case .tooLarge: self = .tooLarge
        case .encrypted: self = .encrypted
        case .unreadable: self = .unreadable
        }
    }
}

extension Components.Schemas.ValidationError {
    /// Without the prefix the server's validation library adds to our own messages.
    fileprivate var readerMessage: String {
        String(msg.trimmingPrefix("Value error, "))
    }
}
