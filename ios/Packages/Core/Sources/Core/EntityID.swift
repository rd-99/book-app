/// A server id that remembers what it identifies, so a book's id can't be passed where a
/// render's is expected. Use the aliases below (`BookID`, `RenderID`, …).
public struct EntityID<Entity>: RawRepresentable, Hashable, Sendable {
    public let rawValue: String

    public init(rawValue: String) {
        self.rawValue = rawValue
    }

    public init(_ rawValue: String) {
        self.init(rawValue: rawValue)
    }
}

public typealias BookID = EntityID<BookSummary>
public typealias ChapterID = EntityID<Chapter>
public typealias RenderID = EntityID<Render>
public typealias StyleID = EntityID<ArtStyle>
