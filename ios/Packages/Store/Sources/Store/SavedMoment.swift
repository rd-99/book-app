import Core
import Foundation
import SwiftData

/// A place in a book the reader has images of. Every image drawn there, in any style or with a
/// Tweak, belongs to the same Moment.
@Model public final class SavedMoment {
    #Index<SavedMoment>([\.bookID, \.seq], [\.bookID, \.lastDrawnAt])

    @Attribute(.unique) public internal(set) var id: String
    public internal(set) var bookID: String
    /// The last paragraph read at this place, so Moments sort in the order of the story.
    public internal(set) var seq: Int
    public internal(set) var label: String
    public internal(set) var page: String?
    public internal(set) var chapterID: String
    public internal(set) var chapterOrder: Int
    public internal(set) var chapterTitle: String?
    /// When its newest image was drawn.
    public internal(set) var lastDrawnAt: Date
    /// The image that stands for it: the one the reader last looked at.
    public internal(set) var shownRenderID: String
    @Relationship(deleteRule: .cascade, inverse: \SavedImage.moment)
    var images: [SavedImage] = []

    init(at place: Place, in bookID: BookID, showing renderID: RenderID, drawnAt date: Date) {
        id = MomentID(bookID: bookID, seq: place.seq).rawValue
        self.bookID = bookID.rawValue
        seq = place.seq
        label = place.label
        page = place.page
        chapterID = place.chapter.id.rawValue
        chapterOrder = place.chapter.order
        chapterTitle = place.chapter.title
        lastDrawnAt = date
        shownRenderID = renderID.rawValue
    }

    /// The images, oldest first.
    public var renders: [Render] {
        images.sorted { $0.drawnAt < $1.drawnAt }.map(\.render)
    }

    /// The image that stands for it.
    public var shownImage: SavedImage? {
        images.first { $0.id == shownRenderID } ?? images.max { $0.drawnAt < $1.drawnAt }
    }

    public var chapter: Chapter {
        Chapter(id: ChapterID(chapterID), order: chapterOrder, title: chapterTitle)
    }

    public var place: Place {
        Place(seq: seq, label: label, chapter: chapter, page: page)
    }
}
