import Core
import Fixtures
import Foundation
import Testing

@testable import MockBackend

struct LibraryTests {
    @Test func startsWithTheRecordedLibraryMostRecentFirst() async throws {
        let books = try await backend().books()
        #expect(Set(books) == Set(Fixtures.library))
        #expect(books.map(\.updatedAt) == books.map(\.updatedAt).sorted(by: >))
    }

    @Test func aFirstRunStartsEmpty() async throws {
        #expect(try await backend { $0.library = [] }.books().isEmpty)
    }

    @Test func anAddedBookShowsUpNotStarted() async throws {
        let mock = backend { $0.library = [] }
        let added = try await mock.add(dracula.id)
        #expect(!added.isStarted)
        #expect(added.progressLabel == "Not started")
        #expect(try await mock.books() == [added])
    }

    @Test func addingABookTwiceReturnsItUnchanged() async throws {
        let mock = backend()
        let existing = try #require(Fixtures.library.first)
        #expect(try await mock.add(existing.id) == existing)
        #expect(try await mock.books().count == Fixtures.library.count)
    }

    @Test func progressMovesForwardAndBack() async throws {
        let mock = backend()
        let place = try #require(MockCatalog.places.values.first)
        let moved = try await mock.setProgress(of: frankenstein.id, to: place.seq)
        #expect(moved.furthestSeq == place.seq)
        #expect(moved.progressLabel == place.label)
        #expect(try await mock.books().first == moved)

        let reset = try await mock.setProgress(of: frankenstein.id, to: 0)
        #expect(reset.progressLabel == "Not started")
    }

    @Test func aNegativePositionIsRefused() async {
        await #expect(throws: ServiceError.invalidInput(field: .position, message: "That isn't a place in this book."))
        {
            try await backend().setProgress(of: frankenstein.id, to: -1)
        }
    }

    @Test func progressNeedsTheBookInTheLibrary() async {
        await #expect(throws: ServiceError.notFound) {
            try await backend { $0.library = [] }.setProgress(of: dracula.id, to: 5)
        }
    }
}
