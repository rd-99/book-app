import Core
import Fixtures
import Testing

@testable import MockBackend

struct CatalogTests {
    @Test(arguments: ["dracula", "DRAC", "Stoker"])
    func searchMatchesTitlesAndAuthors(text: String) async throws {
        let results = try await backend().search(query(text))
        #expect(results.map(\.id) == [dracula.id])
    }

    @Test func searchCanFindNothing() async throws {
        #expect(try await backend().search(query("zzz")).isEmpty)
    }

    @Test func detailsAreTheRecordedChapters() async throws {
        #expect(try await backend().details(of: dracula.id) == Fixtures.dracula)
    }

    @Test func aBookWithoutRecordedDetailsGetsTenChapters() async throws {
        let details = try await backend().details(of: frankenstein.id)
        #expect(details.chapters.map(\.order) == Array(1...10))
    }

    @Test func anUnknownBookIsNotFound() async {
        await #expect(throws: ServiceError.notFound) { try await backend().details(of: unknownBook) }
    }
}
