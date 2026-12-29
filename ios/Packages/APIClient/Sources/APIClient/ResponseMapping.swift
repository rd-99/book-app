import Core
import Foundation

// API responses → Core's types. The only place that reads generated response types.

extension BookSummary {
    init(_ response: Components.Schemas.BookSummaryOut) {
        self.init(
            id: BookID(response.id),
            title: response.title,
            authors: response.authors,
            pageEdition: response.pages
        )
    }
}

extension BookDetails {
    init(_ response: Components.Schemas.BookOut) {
        self.init(
            summary: BookSummary(
                id: BookID(response.id),
                title: response.title,
                authors: response.authors,
                pageEdition: response.pages
            ),
            wordCount: response.wordCount,
            chapters: response.chapters.map(Chapter.init)
        )
    }
}

extension Chapter {
    init(_ response: Components.Schemas.ChapterOut) {
        self.init(id: ChapterID(response.id), order: response.order, title: response.title)
    }
}

extension LibraryBook {
    init(_ response: Components.Schemas.LibraryBookOut) {
        self.init(
            book: BookSummary(response.book),
            furthestSeq: response.furthestSeq,
            progressLabel: response.progressLabel,
            styleOverride: response.styleId.map(StyleID.init(_:)),
            addedAt: response.addedAt,
            updatedAt: response.updatedAt
        )
    }
}

extension ArtStyle {
    init(_ response: Components.Schemas.StyleOut) {
        self.init(id: StyleID(response.id), name: response.name, description: response.description)
    }

    /// The server describes only the reader's own styles.
    var isBuiltIn: Bool { description == nil }
}

extension Place {
    init(_ response: Components.Schemas.CandidateOut) {
        self.init(
            seq: response.seq,
            label: response.label,
            chapter: Chapter(response.chapter),
            page: response.page
        )
    }
}

extension LocateResult {
    /// Anything that isn't clearly one place or a choice counts as not found, so an odd reply
    /// asks the reader to try again instead of guessing a position.
    init(_ response: Components.Schemas.LocateOut) {
        let places = response.candidates.map(Place.init)
        switch response.confidence {
        case .high where places.count == 1: self = .exact(places[0])
        case .medium where !places.isEmpty: self = .choices(places)
        case .high, .medium, .low: self = .notFound
        }
    }
}

extension Render {
    /// Throws `ServiceError.unexpected` for a done render with no usable image.
    init(_ response: Components.Schemas.RenderOut) throws {
        self.init(
            id: RenderID(response.renderId),
            bookID: BookID(response.bookId),
            seq: response.seq,
            styleID: StyleID(response.styleId),
            tweak: response.tweak,
            variant: response.variant,
            status: try RenderStatus(response.status, imageURL: response.imageUrl)
        )
    }
}

extension RenderStatus {
    init(_ status: Components.Schemas.RenderStatus, imageURL: String?) throws {
        switch status {
        case .queued: self = .queued
        case .running: self = .running
        case .failed: self = .failed
        case .done: self = .done(imageURL: try URL(ofImage: imageURL))
        }
    }
}

extension ServerMoment {
    /// Throws `ServiceError.unexpected` for an image with no usable address.
    init(_ response: Components.Schemas.MomentOut) throws {
        self.init(
            id: ServerMomentID(response.id),
            bookID: BookID(response.bookId),
            place: Place(
                seq: response.seq,
                label: response.label,
                chapter: Chapter(response.chapter),
                page: response.page
            ),
            isFavorite: response.favorite,
            shownRenderID: RenderID(response.shownRenderId),
            images: try response.images.map { image in
                let url = try URL(ofImage: image.imageUrl)
                let render = Render(
                    id: RenderID(image.renderId),
                    bookID: BookID(response.bookId),
                    seq: response.seq,
                    styleID: StyleID(image.styleId),
                    tweak: image.tweak,
                    variant: image.variant,
                    status: .done(imageURL: url)
                )
                return Image(render: render, url: url, drawnAt: image.drawnAt)
            }
        )
    }
}

extension URL {
    fileprivate init(ofImage address: String?) throws {
        guard let url = address.flatMap(URL.init(string:)), ["http", "https"].contains(url.scheme) else {
            throw ServiceError.unexpected
        }
        self = url
    }
}
