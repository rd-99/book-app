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

    func moments() throws -> [ServerMoment] {
        try modelContext.fetch(FetchDescriptor<SavedMoment>(sortBy: [SortDescriptor(\.seq)])).map(\.serverMoment)
    }

    func serverID(of id: MomentID) throws -> ServerMomentID? {
        try savedMoment(id)?.serverID.map { ServerMomentID($0) }
    }

    private func savedMoment(_ id: MomentID) throws -> SavedMoment? {
        let id = id.rawValue
        return try modelContext.fetch(FetchDescriptor<SavedMoment>(predicate: #Predicate { $0.id == id })).first
    }

    // MARK: The server's Moments

    func replaceMoments(of bookID: BookID, with latest: [ServerMoment], askedAt: Date) throws {
        let id = bookID.rawValue
        let kept = try modelContext.fetch(FetchDescriptor<SavedMoment>(predicate: #Predicate { $0.bookID == id }))
        let keptByID = Dictionary(kept.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        for moment in latest {
            if let existing = keptByID[moment.momentID.rawValue] {
                try update(existing, from: moment, askedAt: askedAt)
            } else if let image = moment.images.first(where: { $0.render.id == moment.shownRenderID }) {
                let added = SavedMoment(moment, showing: image)
                modelContext.insert(added)
                for image in moment.images { add(image, to: added) }
                added.lastDrawnAt = moment.images.map(\.drawnAt).max() ?? image.drawnAt
            }
        }
        let latestIDs = Set(latest.map(\.momentID.rawValue))
        for moment in kept where !latestIDs.contains(moment.id) { try removeOldImages(of: moment, askedAt: askedAt) }
        try modelContext.save()
    }

    /// Unchanged values aren't set, so the lists showing them don't redraw.
    private func update(_ moment: SavedMoment, from latest: ServerMoment, askedAt: Date) throws {
        // What the reader chose before the server kept Moments never reached it, so theirs wins.
        let isNewToServer = moment.serverID != latest.id.rawValue
        let wasJustSent = moment.sentAt.map { $0 > askedAt } ?? false
        moment.set(\.serverID, to: latest.id.rawValue)
        moment.set(\.label, to: latest.place.label)
        moment.set(\.page, to: latest.place.page)
        moment.set(\.chapterID, to: latest.place.chapter.id.rawValue)
        moment.set(\.chapterOrder, to: latest.place.chapter.order)
        moment.set(\.chapterTitle, to: latest.place.chapter.title)

        let images = updateImages(of: moment, from: latest, askedAt: askedAt)
        moment.set(\.lastDrawnAt, to: images.map(\.drawnAt).max() ?? moment.lastDrawnAt)

        let unsentFavorite = try pendingEdit(PendingEdit.Kind.favorite.key(for: moment.id))
        if unsentFavorite == nil, !wasJustSent, moment.isFavorite != latest.isFavorite {
            if isNewToServer, moment.isFavorite {
                try keepToSend(.favorite(moment.momentID, true))
            } else {
                moment.isFavorite = latest.isFavorite
            }
        }

        let unsentImage = try pendingEdit(PendingEdit.Kind.shownImage.key(for: moment.id))
        let own = images.first { $0.id == moment.shownRenderID }
        if own == nil, let unsentImage { modelContext.delete(unsentImage) }
        let keepsOwn = own != nil && (unsentImage != nil || wasJustSent || isNewToServer)
        if keepsOwn, unsentImage == nil, !wasJustSent, moment.shownRenderID != latest.shownRenderID.rawValue {
            try keepToSend(.shownImage(moment.momentID, moment.shownRender))
        }
        if let shown = keepsOwn ? own : images.first(where: { $0.id == latest.shownRenderID.rawValue }) {
            moment.set(\.shownRenderID, to: shown.id)
            moment.set(\.shownImageURL, to: shown.url)
        }
    }

    /// Returns the images the Moment has after: the server's, and any kept since it was asked.
    private func updateImages(of moment: SavedMoment, from latest: ServerMoment, askedAt: Date) -> [SavedImage] {
        let kept = Dictionary(moment.images.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        var images = latest.images.map { image in
            guard let existing = kept[image.render.id.rawValue] else { return add(image, to: moment) }
            if existing.url != image.url { existing.url = image.url }
            if existing.drawnAt != image.drawnAt { existing.drawnAt = image.drawnAt }
            return existing
        }
        let latestIDs = Set(images.map(\.id))
        for image in kept.values where !latestIDs.contains(image.id) {
            if image.drawnAt > askedAt { images.append(image) } else { modelContext.delete(image) }
        }
        return images
    }

    @discardableResult private func add(_ image: ServerMoment.Image, to moment: SavedMoment) -> SavedImage {
        let added = SavedImage(image.render, url: image.url, drawnAt: image.drawnAt)
        modelContext.insert(added)
        added.moment = moment
        return added
    }

    /// For a Moment that isn't in the server's answer: removes it, unless it has an image from since.
    private func removeOldImages(of moment: SavedMoment, askedAt: Date) throws {
        let recent = moment.images.filter { $0.drawnAt > askedAt }
        guard let first = recent.min(by: { $0.drawnAt < $1.drawnAt }) else {
            for kind in [PendingEdit.Kind.favorite, .shownImage] {
                if let edit = try pendingEdit(kind.key(for: moment.id)) { modelContext.delete(edit) }
            }
            modelContext.delete(moment)
            return
        }
        for image in moment.images where image.drawnAt <= askedAt { modelContext.delete(image) }
        if !recent.contains(where: { $0.id == moment.shownRenderID }) {
            moment.shownRenderID = first.id
            moment.shownImageURL = first.url
        }
    }

    // MARK: The reader's changes

    func apply(_ edit: ReaderEdit) throws {
        guard try change(edit) else { return }
        try keepToSend(edit)
        try modelContext.save()
    }

    private func keepToSend(_ edit: ReaderEdit) throws {
        if let earlier = try pendingEdit(PendingEdit.Fields(edit).key) {
            earlier.replace(with: edit)
        } else {
            modelContext.insert(PendingEdit(edit))
        }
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
        switch unsent.edit {
        case .favorite(let id, _), .shownImage(let id, _): try savedMoment(id)?.sentAt = .now
        case .progress, .style: break
        }
        try modelContext.save()
    }

    private func pendingEdit(_ key: String) throws -> PendingEdit? {
        try modelContext.fetch(FetchDescriptor<PendingEdit>(predicate: #Predicate { $0.key == key })).first
    }

    // MARK: What only the app sees

    func save(_ event: AppEvent) throws {
        modelContext.insert(PendingEvent(event))
        try modelContext.save()
    }

    func unsentEvents() throws -> [AppEvent] {
        try modelContext.fetch(FetchDescriptor<PendingEvent>(sortBy: [SortDescriptor(\.occurredAt)]))
            .compactMap(\.event)
    }

    func settle(_ event: AppEvent) throws {
        let id = event.id
        for sent in try modelContext.fetch(FetchDescriptor<PendingEvent>(predicate: #Predicate { $0.id == id })) {
            modelContext.delete(sent)
        }
        try modelContext.save()
    }

    // MARK: Everything

    func wipe() throws {
        // One at a time: deleting in bulk skips the images' link to their Moment, and fails.
        for moment in try modelContext.fetch(FetchDescriptor<SavedMoment>()) { modelContext.delete(moment) }
        try modelContext.delete(model: CachedBook.self)
        try modelContext.delete(model: CachedStyle.self)
        try modelContext.delete(model: PendingEdit.self)
        try modelContext.delete(model: PendingEvent.self)
        try modelContext.save()
    }
}

extension SavedMoment {
    fileprivate func set<Value: Equatable>(_ field: ReferenceWritableKeyPath<SavedMoment, Value>, to value: Value) {
        if self[keyPath: field] != value { self[keyPath: field] = value }
    }
}
