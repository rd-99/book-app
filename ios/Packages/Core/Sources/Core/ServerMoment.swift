import Foundation

public typealias ServerMomentID = EntityID<ServerMoment>

/// A Moment as the server has it: a place in a book, with the reader's finished images of it.
public struct ServerMoment: Identifiable, Hashable, Sendable {
    public let id: ServerMomentID
    public let bookID: BookID
    public let place: Place
    public let isFavorite: Bool
    /// The image that stands for it: the reader's choice, or else its first.
    public let shownRenderID: RenderID
    /// Oldest first, never empty.
    public let images: [Image]

    public struct Image: Hashable, Sendable {
        public let render: Render
        public let url: URL
        /// When the reader first had it.
        public let drawnAt: Date

        public init(render: Render, url: URL, drawnAt: Date) {
            self.render = render
            self.url = url
            self.drawnAt = drawnAt
        }
    }

    public init(
        id: ServerMomentID, bookID: BookID, place: Place, isFavorite: Bool, shownRenderID: RenderID, images: [Image]
    ) {
        self.id = id
        self.bookID = bookID
        self.place = place
        self.isFavorite = isFavorite
        self.shownRenderID = shownRenderID
        self.images = images
    }

    public var momentID: MomentID { MomentID(bookID: bookID, seq: place.seq) }
}
