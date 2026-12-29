import Core

// Core's types → API requests. The only place that builds generated request types.

extension Components.Schemas.AddToLibraryRequest {
    init(_ bookID: BookID) {
        self.init(bookId: bookID.rawValue)
    }
}

// Each changes one thing: what isn't sent stays as it is.
extension Components.Schemas.LibraryBookUpdate {
    init(progress seq: Int) {
        self.init(furthestSeq: seq)
    }

    /// Nil is sent as an empty `style`, which goes back to the reader's default.
    init(style styleID: StyleID?) {
        self.init(style: .init(styleId: styleID?.rawValue))
    }
}

extension Components.Schemas.StyleRequest {
    init(_ draft: StyleDraft) {
        self.init(name: draft.name, description: draft.description)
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

// Each changes one thing, like a library book's.
extension Components.Schemas.MomentUpdate {
    init(favorite isFavorite: Bool) {
        self.init(favorite: isFavorite, shownRenderId: nil)
    }

    init(shown renderID: RenderID) {
        self.init(favorite: nil, shownRenderId: renderID.rawValue)
    }
}

extension Components.Schemas.ReportRequest {
    init(_ id: RenderID, because reason: ReportReason) {
        self.init(renderId: id.rawValue, reason: .init(reason))
    }
}

extension Components.Schemas.ReportReason {
    init(_ reason: ReportReason) {
        switch reason {
        case .wrongMoment: self = .wrongMoment
        case .characterLooksWrong: self = .characterLooksWrong
        case .spoiler: self = .spoiler
        case .somethingElse: self = .somethingElse
        }
    }
}

extension Components.Schemas.EventRequest {
    init(_ event: AppEvent) {
        switch event.kind {
        case .momentOpenedOffline(let momentID):
            self.init(
                id: event.id.uuidString, name: .momentOpenedOffline, occurredAt: event.occurredAt,
                props: .init(bookId: momentID.bookID.rawValue, seq: momentID.seq))
        }
    }
}
