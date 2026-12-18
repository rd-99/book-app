import Core

// Core's types → API requests. The only place that builds generated request types.

extension Components.Schemas.AddToLibraryRequest {
    init(_ bookID: BookID) {
        self.init(bookId: bookID.rawValue)
    }
}

extension Components.Schemas.LocateRequest {
    init(_ query: LocateQuery) {
        switch query {
        case .photo(let text, let footer):
            self.init(input: .photo, text: text, footerHint: footer)
        case .phrase(let phrase):
            self.init(input: .phrase, text: phrase.text)
        case .page(let page):
            self.init(input: .page, text: page)
        case .chapter(let id, let point):
            self.init(input: .chapter, chapterId: id.rawValue, point: .init(point))
        }
    }
}

extension Components.Schemas.ChapterPoint {
    init(_ point: ChapterPoint) {
        switch point {
        case .start: self = .start
        case .middle: self = .middle
        case .end: self = .end
        }
    }
}

extension Components.Schemas.RenderRequest {
    init(_ request: RenderRequest) {
        self.init(
            bookId: request.bookID.rawValue,
            seq: request.seq,
            styleId: request.styleID.rawValue,
            tweak: request.tweak?.text
        )
    }
}
