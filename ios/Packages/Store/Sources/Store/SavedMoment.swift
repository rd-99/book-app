import Core
import Foundation
import SwiftData

/// A place in a book the reader has images of. Every image drawn there, in any style or with a
/// Tweak, belongs to the same Moment.
@Model public final class SavedMoment {
    #Index<SavedMoment>([\.bookID, \.seq], [\.bookID, \.lastDrawnAt])

    @Attribute(.unique) public internal(set) var id: String
    /// The server's id for it. Nil until the server's Moments have been read with it among them.
    var serverID: String?
    /// When a change to it last reached the server, so that a list asked for earlier can't undo it.
    var sentAt: Date?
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
    /// That image's address, kept here so that a list doesn't have to look its images up.
    public internal(set) var shownImageURL: URL
    public internal(set) var isFavorite = false
    @Relationship(deleteRule: .cascade, inverse: \SavedImage.moment)
    var images: [SavedImage] = []

    init(at place: Place, in bookID: BookID, showing renderID: RenderID, at url: URL, drawnAt date: Date) {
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
        shownImageURL = url
    }

    /// One the server has and the phone doesn't yet. Its images are added on their own.
    convenience init(_ moment: ServerMoment, showing image: ServerMoment.Image) {
        self.init(
            at: moment.place, in: moment.bookID, showing: image.render.id, at: image.url, drawnAt: image.drawnAt)
        serverID = moment.id.rawValue
        isFavorite = moment.isFavorite
    }

    /// The images, oldest first.
    public var renders: [Render] {
        images.sorted { $0.drawnAt < $1.drawnAt }.map(\.render)
    }

    public var momentID: MomentID { MomentID(bookID: BookID(bookID), seq: seq) }

    /// The image that stands for it.
    public var shownRender: RenderID { RenderID(shownRenderID) }

    /// Where in its chapter it is, for a list that already says the chapter, e.g. "p. 19".
    public var positionInChapter: String {
        label.split(separator: " · ").last.map(String.init) ?? label
    }

    public var chapter: Chapter {
        Chapter(id: ChapterID(chapterID), order: chapterOrder, title: chapterTitle)
    }

    public var place: Place {
        Place(seq: seq, label: label, chapter: chapter, page: page)
    }

    /// As the server would give it, for the mock.
    var serverMoment: ServerMoment {
        ServerMoment(
            id: ServerMomentID(serverID ?? id), bookID: BookID(bookID), place: place, isFavorite: isFavorite,
            shownRenderID: shownRender,
            images: images.sorted { $0.drawnAt < $1.drawnAt }.map {
                ServerMoment.Image(render: $0.render, url: $0.url, drawnAt: $0.drawnAt)
            })
    }
}
