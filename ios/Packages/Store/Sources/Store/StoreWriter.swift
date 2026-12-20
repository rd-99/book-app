import Core
import Foundation
import SwiftData

/// Reads and writes the store in its own context, one call at a time.
@ModelActor actor StoreWriter {
    // MARK: Books

    func books() throws -> [LibraryBook] {
        try modelContext.fetch(FetchDescriptor<CachedBook>(sortBy: [SortDescriptor(\.updatedAt, order: .reverse)]))
            .map(\.libraryBook)
    }

    func replaceBooks(with books: [LibraryBook]) throws {
        let ids = books.map(\.id.rawValue)
        for gone in try modelContext.fetch(FetchDescriptor<CachedBook>(predicate: #Predicate { !ids.contains($0.id) }))
        {
            modelContext.delete(gone)
        }
        for book in books { try upsert(book) }
        try modelContext.save()
    }

    func save(_ book: LibraryBook) throws {
        try upsert(book)
        try modelContext.save()
    }

    private func upsert(_ book: LibraryBook) throws {
        if let existing = try cachedBook(book.id) {
            // Unchanged rows aren't touched, so the lists showing them don't redraw.
            if existing.libraryBook != book { existing.update(from: book) }
        } else {
            modelContext.insert(CachedBook(book))
        }
    }

    private func cachedBook(_ id: BookID) throws -> CachedBook? {
        let id = id.rawValue
        return try modelContext.fetch(FetchDescriptor<CachedBook>(predicate: #Predicate { $0.id == id })).first
    }

    // MARK: Styles

    func customStyles() throws -> [ArtStyle] { try cachedStyles().map(\.artStyle) }

    func replaceCustomStyles(with styles: [ArtStyle]) throws {
        let kept = try cachedStyles()
        guard kept.map(\.artStyle) != styles else { return }
        for gone in kept where !styles.contains(where: { $0.id.rawValue == gone.id }) { modelContext.delete(gone) }
        for (position, style) in styles.enumerated() { try upsert(style, at: position) }
        try modelContext.save()
    }

    func save(_ style: ArtStyle) throws {
        let kept = try cachedStyles()
        let position = kept.first { $0.id == style.id.rawValue }?.position ?? (kept.last?.position ?? -1) + 1
        try upsert(style, at: position)
        try modelContext.save()
    }

    private func upsert(_ style: ArtStyle, at position: Int) throws {
        if let existing = try cachedStyles().first(where: { $0.id == style.id.rawValue }) {
            existing.name = style.name
            existing.text = style.description ?? ""
            existing.position = position
        } else {
            modelContext.insert(CachedStyle(style, at: position))
        }
    }

    private func cachedStyles() throws -> [CachedStyle] {
        try modelContext.fetch(FetchDescriptor<CachedStyle>(sortBy: [SortDescriptor(\.position)]))
    }

    // MARK: Moments

    func save(_ render: Render, at place: Place) throws {
        guard case .done(let url) = render.status else { return }
        let date = Date.now
        let moment: SavedMoment
        if let existing = try savedMoment(MomentID(bookID: render.bookID, seq: place.seq)) {
            moment = existing
        } else {
            moment = SavedMoment(at: place, in: render.bookID, showing: render.id, at: url, drawnAt: date)
            modelContext.insert(moment)
        }
        if let image = moment.images.first(where: { $0.id == render.id.rawValue }) {
            image.url = url
        } else {
            let image = SavedImage(render, url: url, drawnAt: date)
            modelContext.insert(image)
            image.moment = moment
            moment.lastDrawnAt = date
        }
        try modelContext.save()
    }

    func apply(_ edit: ReaderEdit) throws {
        switch edit {
        case .favorite(let id, let isFavorite):
            try savedMoment(id)?.isFavorite = isFavorite
        case .shownImage(let id, let renderID):
            guard let moment = try savedMoment(id), moment.shownRenderID != renderID.rawValue,
                let image = moment.images.first(where: { $0.id == renderID.rawValue })
            else { return }
            moment.shownRenderID = image.id
            moment.shownImageURL = image.url
        }
        try modelContext.save()
    }

    func imageCount() throws -> Int {
        try modelContext.fetchCount(FetchDescriptor<SavedImage>())
    }

    private func savedMoment(_ id: MomentID) throws -> SavedMoment? {
        let id = id.rawValue
        return try modelContext.fetch(FetchDescriptor<SavedMoment>(predicate: #Predicate { $0.id == id })).first
    }

    // MARK: Everything

    func wipe() throws {
        // One at a time: deleting in bulk skips the images' link to their Moment, and fails.
        for moment in try modelContext.fetch(FetchDescriptor<SavedMoment>()) { modelContext.delete(moment) }
        try modelContext.delete(model: CachedBook.self)
        try modelContext.delete(model: CachedStyle.self)
        try modelContext.save()
    }
}
