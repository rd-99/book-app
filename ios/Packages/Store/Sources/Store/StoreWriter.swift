import Core
import Foundation
import SwiftData

/// Reads and writes the store in its own context, one call at a time, off the main thread.
///
/// Not a `@ModelActor`: that does its work on whichever thread calls it, which for a screen is the
/// main one.
actor StoreWriter {
    private let modelContext: ModelContext

    init(modelContainer: ModelContainer) {
        modelContext = ModelContext(modelContainer)
    }

    // MARK: Books

    func books() throws -> [LibraryBook] {
        try modelContext.fetch(FetchDescriptor<CachedBook>(sortBy: [SortDescriptor(\.updatedAt, order: .reverse)]))
            .map(\.libraryBook)
    }

    func replaceBooks(with books: [LibraryBook]) throws -> [LibraryBook] {
        let books = try books.map(withUnsentEdits)
        let ids = books.map(\.id.rawValue)
        for gone in try modelContext.fetch(FetchDescriptor<CachedBook>(predicate: #Predicate { !ids.contains($0.id) }))
        {
            modelContext.delete(gone)
        }
        for book in books { try upsert(book) }
        try modelContext.save()
        return books
    }

    func save(_ book: LibraryBook) throws -> LibraryBook {
        let book = try withUnsentEdits(book)
        try upsert(book)
        try modelContext.save()
        return book
    }

    func saveProgress(of book: LibraryBook) throws {
        if let older = try pendingEdit(PendingEdit.Kind.progress.key(for: book.id.rawValue)) {
            modelContext.delete(older)
        }
        _ = try save(book)
    }

    /// The server's copy of a book, with the changes it hasn't been sent yet.
    private func withUnsentEdits(_ book: LibraryBook) throws -> LibraryBook {
        let id = book.id.rawValue
        let progress = try pendingEdit(PendingEdit.Kind.progress.key(for: id))
        let style = try pendingEdit(PendingEdit.Kind.style.key(for: id))
        guard progress != nil || style != nil else { return book }
        var (seq, label, styleID) = (book.furthestSeq, book.progressLabel, book.styleOverride)
        if case .progress(_, let newSeq, let newLabel)? = progress?.edit { (seq, label) = (newSeq, newLabel) }
        if case .style(_, let newStyleID)? = style?.edit { styleID = newStyleID }
        let dates = [book.updatedAt, progress?.madeAt, style?.madeAt].compactMap { $0 }
        return LibraryBook(
            book: book.book, furthestSeq: seq, progressLabel: label, styleOverride: styleID, addedAt: book.addedAt,
            updatedAt: dates.max() ?? book.updatedAt)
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

    func hasImage(_ id: RenderID) throws -> Bool {
        let id = id.rawValue
        return try modelContext.fetchCount(FetchDescriptor<SavedImage>(predicate: #Predicate { $0.id == id })) > 0
    }

    func imageCount() throws -> Int {
        try modelContext.fetchCount(FetchDescriptor<SavedImage>())
    }

    private func savedMoment(_ id: MomentID) throws -> SavedMoment? {
        let id = id.rawValue
        return try modelContext.fetch(FetchDescriptor<SavedMoment>(predicate: #Predicate { $0.id == id })).first
    }

    // MARK: The reader's changes

    func apply(_ edit: ReaderEdit) throws {
        guard try change(edit) else { return }
        if let earlier = try pendingEdit(PendingEdit.Fields(edit).key) {
            earlier.replace(with: edit)
        } else {
            modelContext.insert(PendingEdit(edit))
        }
        try modelContext.save()
    }

    /// Returns whether anything changed.
    private func change(_ edit: ReaderEdit) throws -> Bool {
        switch edit {
        case .progress(let id, let seq, let label):
            guard let book = try cachedBook(id), book.furthestSeq != seq else { return false }
            book.furthestSeq = seq
            book.progressLabel = label
            book.updatedAt = .now
        case .style(let id, let styleID):
            guard let book = try cachedBook(id), book.styleOverride != styleID?.rawValue else { return false }
            book.styleOverride = styleID?.rawValue
            book.updatedAt = .now
        case .favorite(let id, let isFavorite):
            guard let moment = try savedMoment(id), moment.isFavorite != isFavorite else { return false }
            moment.isFavorite = isFavorite
        case .shownImage(let id, let renderID):
            guard let moment = try savedMoment(id), moment.shownRenderID != renderID.rawValue,
                let image = moment.images.first(where: { $0.id == renderID.rawValue })
            else { return false }
            moment.shownRenderID = image.id
            moment.shownImageURL = image.url
        }
        return true
    }

    func unsentEdits() throws -> [UnsentEdit] {
        try modelContext.fetch(FetchDescriptor<PendingEdit>(sortBy: [SortDescriptor(\.madeAt)]))
            .compactMap { row in row.edit.map { UnsentEdit(edit: $0, revision: row.revision) } }
    }

    func settle(_ unsent: UnsentEdit) throws {
        guard let row = try pendingEdit(PendingEdit.Fields(unsent.edit).key), row.revision == unsent.revision
        else { return }
        modelContext.delete(row)
        try modelContext.save()
    }

    private func pendingEdit(_ key: String) throws -> PendingEdit? {
        try modelContext.fetch(FetchDescriptor<PendingEdit>(predicate: #Predicate { $0.key == key })).first
    }

    // MARK: Everything

    func wipe() throws {
        // One at a time: deleting in bulk skips the images' link to their Moment, and fails.
        for moment in try modelContext.fetch(FetchDescriptor<SavedMoment>()) { modelContext.delete(moment) }
        try modelContext.delete(model: CachedBook.self)
        try modelContext.delete(model: CachedStyle.self)
        try modelContext.delete(model: PendingEdit.self)
        try modelContext.save()
    }
}
