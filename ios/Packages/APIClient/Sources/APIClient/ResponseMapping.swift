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
        case .done:
            guard let url = imageURL.flatMap(URL.init(string:)), ["http", "https"].contains(url.scheme) else {
                throw ServiceError.unexpected
            }
            self = .done(imageURL: url)
        }
    }
}
