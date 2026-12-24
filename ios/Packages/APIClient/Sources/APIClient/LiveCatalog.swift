import Core

extension LiveBackend: CatalogService {
    public func search(_ query: CatalogQuery) async throws -> [BookSummary] {
        try await answer { try await $0.searchCatalog(query: .init(q: query.text)).ok.body.json }
            .books.map(BookSummary.init)
    }

    public func details(of bookID: BookID) async throws -> BookDetails {
        BookDetails(try await answer { try await $0.getBook(path: .init(bookId: bookID.rawValue)).ok.body.json })
    }
}
