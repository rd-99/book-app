import Core

extension LiveBackend: LibraryService {
    public func books() async throws -> [LibraryBook] {
        try await answer { try await $0.listLibrary().ok.body.json }.books.map(LibraryBook.init)
    }

    public func add(_ bookID: BookID) async throws -> LibraryBook {
        LibraryBook(
            try await answer {
                switch try await $0.addToLibrary(body: .json(.init(bookID))) {
                case .ok(let there): try there.body.json
                case let answer: try answer.created.body.json
                }
            })
    }

    public func setProgress(of bookID: BookID, to seq: Int) async throws -> LibraryBook {
        try await update(bookID, with: .init(progress: seq))
    }

    public func setStyle(of bookID: BookID, to styleID: StyleID?) async throws -> LibraryBook {
        try await update(bookID, with: .init(style: styleID))
    }

    private func update(
        _ bookID: BookID, with change: Components.Schemas.LibraryBookUpdate
    ) async throws -> LibraryBook {
        LibraryBook(
            try await answer {
                try await $0.updateLibraryBook(path: .init(bookId: bookID.rawValue), body: .json(change)).ok.body.json
            })
    }
}
