import Foundation

/// What a render is doing before it's done, in order.
public enum RenderStage: String, CaseIterable, Hashable, Sendable {
    /// In the queue.
    case waiting
    /// Working out what to draw from the book's text.
    case reading
    case drawing

    /// What the reader sees while it's going on.
    public var title: String {
        switch self {
        case .waiting: "Waiting for the artist"
        case .reading: "Reading the page"
        case .drawing: "Drawing the moment"
        }
    }
}

/// Something that happened to a render. `completed` and `failed` are always the last.
public enum RenderEvent: Hashable, Sendable {
    /// This stage began, so the ones before it are over.
    case stage(RenderStage)
    case completed(imageURL: URL)
    /// It couldn't be drawn. Asking again starts over.
    case failed
}
