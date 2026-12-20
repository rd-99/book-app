import Foundation

/// A screen that something outside the app opens (PRODUCT.md §11 "Navigation map"): the Capture page
/// control and Siri, or a tap on a notification or a Live Activity.
///
/// As a URL it's `bookapp://capture` or `bookapp://moment?book=…&seq=…&render=…`.
public enum DeepLink: Hashable, Sendable {
    /// Capture, for the book the reader is on.
    case capture
    /// An image, done or still being drawn, and the place in the book it shows.
    case moment(RenderID, in: BookID, seq: Int)

    private static let scheme = "bookapp"
    private static let captureHost = "capture"
    private static let momentHost = "moment"

    /// Nil for a URL that isn't one of these.
    public init?(_ url: URL) {
        guard url.scheme == Self.scheme, let parts = URLComponents(url: url, resolvingAgainstBaseURL: false)
        else { return nil }
        func value(_ name: String) -> String? { parts.queryItems?.first { $0.name == name }?.value }
        switch parts.host {
        case Self.captureHost: self = .capture
        case Self.momentHost:
            guard let render = value("render"), let book = value("book"), let seq = value("seq").flatMap(Int.init)
            else { return nil }
            self = .moment(RenderID(render), in: BookID(book), seq: seq)
        default: return nil
        }
    }

    public var url: URL? {
        var parts = URLComponents()
        parts.scheme = Self.scheme
        switch self {
        case .capture: parts.host = Self.captureHost
        case .moment(let renderID, let bookID, let seq):
            parts.host = Self.momentHost
            parts.queryItems = [
                URLQueryItem(name: "book", value: bookID.rawValue), URLQueryItem(name: "seq", value: "\(seq)"),
                URLQueryItem(name: "render", value: renderID.rawValue),
            ]
        }
        return parts.url
    }

    /// The screens to show on top of the Library, so that going back from a screen leads where it
    /// would have if the reader had walked there. None, which is the Library, if they aren't on a book.
    public func path(currentBook: BookID?) -> [Route] {
        switch self {
        case .capture: currentBook.map { [.bookHome($0), .capture($0)] } ?? []
        case .moment(let renderID, let bookID, _): [.bookHome(bookID), .moment(renderID)]
        }
    }

    /// Whether a screen already shows what this opens.
    public func isShown(by route: Route?) -> Bool {
        guard case .moment(let renderID, let bookID, let seq) = self else { return false }
        return switch route {
        case .moment(let shown): shown == renderID
        case .newMoment(let shownBook, let place): shownBook == bookID && place.seq == seq
        default: false
        }
    }
}
