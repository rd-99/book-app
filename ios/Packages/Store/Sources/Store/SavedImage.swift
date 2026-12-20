import Core
import Foundation
import SwiftData

/// One finished image of a Moment. The picture itself is in the image cache, under its URL.
@Model public final class SavedImage {
    /// The render's id.
    @Attribute(.unique) public internal(set) var id: String
    public internal(set) var url: URL
    public internal(set) var styleID: String
    public internal(set) var tweak: String?
    public internal(set) var variant: Int
    public internal(set) var drawnAt: Date
    public internal(set) var moment: SavedMoment?

    init(_ render: Render, url: URL, drawnAt date: Date) {
        id = render.id.rawValue
        self.url = url
        styleID = render.styleID.rawValue
        tweak = render.tweak
        variant = render.variant
        drawnAt = date
    }

    public var renderID: RenderID { RenderID(id) }

    var render: Render {
        Render(
            id: renderID,
            bookID: BookID(moment?.bookID ?? ""),
            seq: moment?.seq ?? 0,
            styleID: StyleID(styleID),
            tweak: tweak,
            variant: variant,
            status: .done(imageURL: url)
        )
    }
}
