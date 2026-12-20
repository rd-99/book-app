import Core
import SwiftData

/// One of the reader's own styles, as the server last sent it.
@Model public final class CachedStyle {
    @Attribute(.unique) public internal(set) var id: String
    public internal(set) var name: String
    public internal(set) var text: String
    /// Its place among them, oldest first.
    public internal(set) var position: Int

    init(_ style: ArtStyle, at position: Int) {
        id = style.id.rawValue
        name = style.name
        text = style.description ?? ""
        self.position = position
    }

    public var artStyle: ArtStyle { ArtStyle(id: StyleID(id), name: name, description: text) }
}
